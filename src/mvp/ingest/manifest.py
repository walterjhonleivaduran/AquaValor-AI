import csv
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import ZipFile

from openpyxl import load_workbook

from mvp.ids import sha256, stable_id
from mvp.schemas import DocumentRecord, Domain

ARCHIVES = {Domain.tech: "P05_Corpus_documental.zip", Domain.econ: "Corpus_Economico_Comercial_P05.zip"}
INVENTORIES = {Domain.tech: "P05_Inventario_del_corpus.xlsx", Domain.econ: "Inventario_Base_Economico_Comercial_P05.xlsx"}
DB_NAMES = {Domain.tech: "tecnico_cientifica.db", Domain.econ: "economico_comercial.db"}
ECON_ROOT = "Corpus_Economico_Comercial/"
SLICE = {
    Domain.tech: {"D001", "D002", "D004", "D006", "D007", "D008", "D009", "D010", "D012", "D013"},
    Domain.econ: {"D007", "D013", "D021", "D037", "D038", "D061", "S004"},
}
ROUTE_NAMES = {"Tilapia": "tilapia", "Anchoveta": "anchoveta", "Atún": "atun"}
LANGUAGES = {
    "Español": "es", "Portugués": "pt", "Inglés": "en", "Tailandés": "th",
    "ES": "es", "PT": "pt", "EN": "en", "TH": "th",
}


@dataclass(frozen=True)
class Corpus:
    archive: Path
    domain: Domain
    version: str
    records: list[DocumentRecord]
    members: dict[str, str]
    metadata: dict[str, dict]


def validate_archive(archive: ZipFile) -> set[str]:
    names = set()
    normalized = set()
    for entry in archive.infolist():
        name = entry.orig_filename.rstrip("/")
        parts = name.split("/")
        if (
            any(not x or x in (".", "..") or x.rstrip(" .") != x for x in parts)
            or "\\" in name or "\x00" in name or ":" in name or stat.S_ISLNK(entry.external_attr >> 16)
            or entry.flag_bits & 1 or name.casefold() in normalized
        ):
            raise ValueError(f"Ruta, cifrado o tipo ZIP no admitido: {name!r}")
        if entry.file_size > 256 * 1024**2:
            raise ValueError(f"Tamaño ZIP fuera del límite: {name!r}")
        normalized.add(name.casefold())
        if not entry.is_dir():
            names.add(name)
    return names


def rows(workbook, tab, header):
    sheet = workbook[tab]
    body = sheet.iter_rows(values_only=True)
    headings = None
    for index, row in enumerate(body, start=1):
        if index == header:
            headings = row
        elif index > header:
            item = dict(zip(headings, row))
            if re.fullmatch(r"[DS]\d{3}", str(item.get("ID"))):
                yield item


def verifiable_file(archive: ZipFile, name: str, digest: str, expected_size: int | None):
    info = archive.getinfo(name)
    if expected_size is not None and info.file_size != expected_size:
        raise ValueError(f"Tamaño discrepante: {name}")
    with archive.open(info) as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != digest:
        raise ValueError(f"SHA-256 discrepante: {name}")


def open_corpus(data: Path, domain: Domain, slice_only: bool, pipeline: str) -> Corpus:
    folder = data / "raw" / domain.value
    archive_path = folder / ARCHIVES[domain]
    inventory = folder / INVENTORIES[domain]
    version = stable_id(domain.value, sha256(archive_path), sha256(inventory), slice_only, pipeline)
    records = []
    members = {}
    metadata = {}
    book = load_workbook(inventory, read_only=True, data_only=True)
    try:
        with ZipFile(archive_path) as archive:
            names = validate_archive(archive)
            if domain == Domain.tech:
                raw = csv.DictReader(io.StringIO(archive.read("MANIFIESTO.tsv").decode("utf-8-sig")), delimiter="\t")
                by_id = {r["ID"]: r for r in rows(book, "Corpus", 4)}
                entries = [
                    (
                        f"Documentos/{r['Archivo']}",
                        r["SHA-256"],
                        None,
                        r["Página fuente"],
                        r["Licencia"],
                    )
                    for r in raw
                ]
                scope = {n for n in names if n.startswith("Documentos/")}
            else:
                raw = json.loads(archive.read(ECON_ROOT + "03_Inventarios/MANIFIESTO.json"))
                internal = archive.read(ECON_ROOT + "03_Inventarios/" + inventory.name)
                if internal != inventory.read_bytes():
                    raise ValueError("Los inventarios interno y externo no coinciden")
                by_id = {
                    r["ID"]: r
                    for tab in ("Corpus documental", "Datasets estructurados")
                    for r in rows(book, tab, 6)
                }
                entries = [(ECON_ROOT + r["ruta"], r["sha256"], r["bytes"], r["origen_resuelto"] or r["consulta"], r["licencia"]) for r in raw]
                scope = {n for n in names if n.startswith((ECON_ROOT + "01_Documentos/", ECON_ROOT + "02_Datasets_Estructurados/"))}
            entry_names = {item[0] for item in entries}
            if entry_names != scope or len(entry_names) != len(entries):
                raise ValueError("El manifiesto no cubre el alcance del ZIP de forma unívoca")
            for member, digest, size, url, license_name in entries:
                verifiable_file(archive, member, digest, size)
                file = PurePosixPath(member)
                source_id = file.name[:4]
                key = f"{domain.value}:{file.stem}" if file.name.startswith("S") else f"{domain.value}:{source_id}"
                row = by_id[source_id]
                if file.name not in str(row.get("Archivo en ZIP")):
                    raise ValueError(f"El inventario no contiene {file.name}")
                if domain == Domain.tech and row.get("Licencia") != license_name:
                    raise ValueError(f"Licencia discrepante para {file.name}")
                exclusion = None
                if source_id == "S012" or not license_name or license_name == "No verificado":
                    exclusion = "Permiso específico del extracto sin confirmar"
                elif slice_only and source_id not in SLICE[domain]:
                    exclusion = "Fuera de la muestra inicial"
                title = row.get("Título") or row.get("Nombre del dataset")
                year = row.get("Año")
                doc = DocumentRecord(
                    document_id=key, domain=domain, title=title,
                    authors=row.get("Autores") or row.get("Institución o autores") or row.get("Institución"),
                    year=int(year) if str(year).isdigit() else None, source_url=url,
                    doi=None if row.get("DOI") in (None, "No reportado") else row["DOI"],
                    original_path=f"{archive_path.name}!/{member}", sha256=digest,
                    format=file.suffix.lower().lstrip("."), language=LANGUAGES.get(row.get("Idioma")),
                    license=license_name or "No verificado", active=exclusion is None,
                    corpus_version=version, accessed_at="2026-12-15",
                    route=ROUTE_NAMES.get(row.get("Ruta prioritaria relacionada")),
                    grade=row.get("Tipo de evidencia"), exclusion_reason=exclusion,
                )
                records.append(doc)
                members[key] = member
                metadata[key] = row
    finally:
        book.close()
    return Corpus(archive_path, domain, version, records, members, metadata)


def version_dir(data: Path, domain: Domain, version: str) -> Path:
    if not re.fullmatch(r"[a-f\d]{20}", version):
        raise ValueError("Versión del corpus no válida")
    return data / "derived" / domain.value / "versions" / version


def selected_version(data: Path, domain: Domain, stage: str = "active") -> str:
    if stage not in {"active", "ingested"}:
        raise ValueError(stage)
    return json.loads((data / "manifests" / f"{domain.value}-{stage}.json").read_text(encoding="utf-8"))["version"]
