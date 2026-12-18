import argparse
import csv
from datetime import date
import hashlib
import io
import json
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from mvp.config import load_settings
from mvp.ids import atomic_json, sha256

TAXA = {"Oreochromis niloticus":"tilapia","Engraulis ringens":"anchoveta","Katsuwonus pelamis":"atun"}
AS_REVISION = "3743eb4f4eef6e219555aae33b4ba86953f97e5c"
AS_URL = f"https://raw.githubusercontent.com/openfigis/RefData/{AS_REVISION}/species/CL_FI_SPECIES_ITEM.csv"
AG_API = "https://agrovoc.fao.org/browse/rest/v1/agrovoc/search"
WO_API = "https://www.marinespecies.org/rest/AphiaRecordsByName/"
CH_API = "https://www.ebi.ac.uk/ols4/api/ontologies/chebi/terms"


def fetch(url):
    request = Request(url, headers={"User-Agent":"MVP-NLP-Pesquero/0.1 (academic metadata subset)"})
    with urlopen(request,timeout=16) as response:
        data = response.read(16*1024**2)
    return data, hashlib.sha256(data).hexdigest()


def write(directory,name,rows):
    target = directory / (name + ".csv")
    with target.open("w",encoding="utf-8",newline="") as stream:
        fields = ["id","category","route","scientific_name","name_en","name_es","source_url"]
        writer = csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return {"file":target.name,"sha256":sha256(target),"rows":len(rows)}


def run(settings):
    out = settings.config_dir.parent/"resources"/"dictionaries"
    out.mkdir(parents=True,exist_ok=True)
    meta = {"scope":"Extracción de etiquetas e identificadores para las tres rutas.", "download_date":date.today().isoformat()}
    try:
        raw, hash_info = fetch(AS_URL)
        asfis = []
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            name = row["Scientific_Name"]
            if name in TAXA:
                asfis.append({"id":row["Alpha3_Code"],"category":"species","scientific_name":name,
                              "route":TAXA[name],"name_en":row["Name_En"],"name_es":row["Name_Es"],"source_url":AS_URL})
        if len(asfis) != len(TAXA):
            raise ValueError("No coinciden las tres especies ASFIS")
        meta["asfis"] = {**write(out,"asfis",asfis),"revision":AS_REVISION,"source_sha256":hash_info,
                        "source":"FAO, FIGIS Reference Data",
                        "terms":"https://www.fao.org/contact-us/terms/en/"}
    except (OSError,ValueError,KeyError) as exc:
        meta["asfis"] = {"status":type(exc).__name__}
    worms = []
    versions = {}
    for name,route in TAXA.items():
        url = WO_API+quote(name)+"?like=false&marine_only=false"
        try:
            data, hash_info = fetch(url)
            matches = [x for x in json.loads(data) if x["scientificname"]==name and x["status"]=="accepted"]
            if len(matches) == 1:
                row=matches[0]
                worms.append({"id":row["AphiaID"],"category":"species","scientific_name":name,
                              "route":route,"source_url":row["url"]})
                versions[name] = {"modified":row.get("modified"),"sha256":hash_info,"citation":row.get("citation")}
        except (OSError,ValueError,KeyError):
            continue
    meta["worms"] = {**write(out,"worms",worms),"records":versions,
                    "terms":"https://www.marinespecies.org/usersrequest.php"}
    labels = {}
    for lang,term in (("en","gelatin"),("es","gelatina")):
        try:
            data, hash_info = fetch(AG_API+"?"+urlencode({"query":term,"lang":lang,"maxhits":5}))
            row = next(x for x in json.loads(data)["results"] if x.get("localname")=="c_3209" and x.get("lang")==lang)
            labels[lang] = (row["prefLabel"],row["uri"],hash_info)
        except (OSError,ValueError,KeyError,StopIteration):
            continue
    ag = [{"id":"c_3209","category":"product","route":"tilapia","name_en":labels.get("en",[""])[0],
           "name_es":labels.get("es",[""])[0],"source_url":next(iter(labels.values()))[1]}] if labels else []
    meta["agrovoc"] = {**write(out,"agrovoc",ag),"license":"CC BY 3.0 IGO (EN y ES)","query_sha256":{k:v[2] for k,v in labels.items()},
                       "terms":"https://aims.fao.org/standards/agrovoc/access-agrovoc"}
    chemicals = []
    checks = {}
    for identifier in ("CHEBI:29108","CHEBI:26710"):
        try:
            data, hash_info = fetch(CH_API+"?"+urlencode({"obo_id":identifier}))
            item = next(t for t in json.loads(data)["_embedded"]["terms"] if t["obo_id"]==identifier)
            chemicals.append({"id":identifier,"category":"substance","name_en":item["label"],"source_url":item["iri"]})
            checks[identifier] = hash_info
        except (OSError,ValueError,KeyError,StopIteration):
            continue
    meta["chebi"] = {**write(out,"chebi",chemicals),"license":"CC BY 4.0","query_sha256":checks,
                     "terms":"https://www.ebi.ac.uk/chebi/about"}
    atomic_json(out/"metadata.json",meta)
    print(json.dumps(meta,ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--config")
    run(load_settings(parser.parse_args().config))
