import csv
from dataclasses import dataclass
import io
import json
import re

from bs4 import BeautifulSoup
from defusedxml import ElementTree
import pandas as pd
import pymupdf


@dataclass(frozen=True)
class Section:
    locator: str
    text: str
    page: int | None = None
    flags: tuple[str, ...] = ()


def sections(data: bytes, fmt: str):
    if fmt == "pdf":
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            for number, page in enumerate(pdf, start=1):
                text = page.get_text("text", sort=True)
                flags = ("ocr_pendiente",) if sum(x.isalpha() for x in text) < 50 else ()
                yield Section(f"p. {number}", text, number, flags)
    elif fmt == "xml":
        root = ElementTree.fromstring(data)
        for node in root.iter():
            node.tag = node.tag.rsplit("}", 1)[-1]
        for index, node in enumerate(root.findall(".//abstract"), start=1):
            yield Section(f"Resumen {index}", " ".join(node.itertext()))
        body = root.find(".//body")
        if body is None:
            body = root
        count = 0
        for item in body.iter():
            if item.tag not in {"p", "table-wrap", "caption"}:
                continue
            count += 1
            text = " ".join(item.itertext())
            yield Section(f"Bloque JATS {count} ({item.tag})", text, flags=("tabla_textual",) if item.tag == "table-wrap" else ())
    elif fmt == "html":
        soup = BeautifulSoup(data, "html.parser")
        region = soup.find("article") or soup.find("main") or soup.body or soup
        for noise in region.select("script,style,nav,footer,header,noscript,form"):
            noise.decompose()
        selected = region.find_all(["p", "h1", "h2", "h3", "table"])
        if not selected:
            yield Section("Cuerpo HTML", region.get_text(" ", strip=True))
        for index, item in enumerate(selected, start=1):
            yield Section(f"Bloque HTML {index} ({item.name})", item.get_text(" ", strip=True), flags=("tabla_textual",) if item.name == "table" else ())
    elif fmt == "docx":
        from docx import Document

        doc = Document(io.BytesIO(data))
        for index, item in enumerate(doc.paragraphs, start=1):
            yield Section(f"Párrafo {index}", item.text)
    elif fmt == "txt":
        yield Section("Texto", data.decode("utf-8-sig"))
    else:
        raise ValueError(f"Formato documental no admitido: {fmt}")


def table_profile(data: bytes, fmt: str) -> dict:
    if fmt == "csv":
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                decoded = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("Codificaci?n CSV sin identificar")
        header_line = decoded.splitlines()[0]
        dialect = csv.Sniffer().sniff(header_line, delimiters=",;\\t")
        reader = csv.reader(io.StringIO(decoded, newline=""), dialect)
        columns = next(reader)
        regular = []
        invalid = []
        for values in reader:
            if not values or not any(value.strip() for value in values):
                continue
            if len(values) == len(columns):
                regular.append(values)
            else:
                invalid.append(reader.line_num)
        frame = pd.DataFrame(regular, columns=columns)
        return {"encoding": encoding, "delimiter": dialect.delimiter, "rows": len(frame),
                "rows_seen": len(frame)+len(invalid), "irregular_rows": len(invalid),
                "irregular_line_examples": invalid[:20], "columns": list(frame.columns),
                "missing_cells": int(frame.apply(lambda col: col.str.strip().eq("")).sum().sum())}
    if fmt == "xlsx":
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=str)
        return {"sheets": {name: {"rows": len(frame), "columns": list(map(str, frame.columns)),
                                 "missing_cells": int(frame.isna().sum().sum())} for name, frame in sheets.items()}}
    value = json.loads(data)
    if isinstance(value, dict):
        return {"keys": list(value), "dimensions": value.get("id"), "shape": value.get("size"),
                "observations": len(value["value"]) if isinstance(value.get("value"), (dict, list)) else None}
    return {"records": len(value) if isinstance(value, list) else None}


def eurostat_rows(data: bytes):
    cube = json.loads(data)
    names, sizes = cube["id"], cube["size"]
    required = ["freq", "reporter", "partner", "product", "flow", "indicators", "time"]
    if names != required or len(sizes) != len(names):
        raise ValueError("La estructura de Eurostat no coincide con el adaptador")
    dimensions = []
    for name, count in zip(names, sizes):
        categories = cube["dimension"][name]["category"]["index"]
        if isinstance(categories, dict):
            categories = [key for key, _ in sorted(categories.items(), key=lambda item: item[1])]
        if len(categories) != count:
            raise ValueError(f"Dimensión incoherente: {name}")
        dimensions.append(categories)
    accepted = {"VALUE_IN_EUROS": "EUR", "QUANTITY_IN_100KG": "100 kg"}
    values = cube["value"]
    entries = values.items() if isinstance(values, dict) else enumerate(values)
    for position, value in entries:
        if value is None:
            continue
        remaining = int(position)
        indices = []
        for size in reversed(sizes):
            remaining, index = divmod(remaining, size)
            indices.append(index)
        if remaining:
            raise ValueError("Posición fuera del cubo Eurostat")
        freq, reporter, partner, hs, flow, indicator, date = [values[index] for values, index in zip(dimensions, reversed(indices))]
        if freq == "M" and reporter == "EU27_2020" and partner == "PE" and flow == "1" and indicator in accepted:
            if re.fullmatch(r"\d{6}", hs) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", date) and isinstance(value, (int, float)):
                yield hs, date, indicator, value, accepted[indicator], reporter, partner, str(position)
