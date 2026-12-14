"""C2 probe (temporary, runs in GitHub Actions only): which packages install, the model
repos' current revisions and files, and each model card's text (for the training-data
cut-off quoted in notes/evidence/). Downloads only from huggingface.co (settings_r2.toml
[models.C2] weight_hosts). Prints; writes nothing to the repository."""
import importlib
import inspect
import json
import sys

from huggingface_hub import HfApi, hf_hub_download

code = sys.argv[1]
repos = {"CHR": ["amazon/chronos-2"], "TFM": ["google/timesfm-2.5-200m-pytorch"],
         "MOI": ["Salesforce/moirai-2.0-R-small"], "TOT": ["Datadog/Toto-Open-Base-1.0"], "TST": []}
mods = {"CHR": ["chronos"], "TFM": ["timesfm"], "MOI": ["uni2ts", "uni2ts.model.moirai2"],
        "TOT": ["toto", "toto.model.toto"], "TST": ["timestral"]}
api = HfApi()
if code == "TST":
    for m in api.list_models(author="mistralai", search="timestral", limit=50):
        print("TST candidate repo:", m.id)
        repos["TST"].append(m.id)
for r in repos[code]:
    try:
        info = api.model_info(r, files_metadata=True)
        print(json.dumps({"repo": r, "sha": info.sha, "last_modified": str(info.last_modified),
                          "files": [(s.rfilename, s.size) for s in info.siblings]}, indent=1))
        p = hf_hub_download(r, "README.md", revision=info.sha)
        print(f"----- README {r} -----")
        print(open(p, encoding="utf-8").read()[:12000])
    except Exception as e:  # noqa: BLE001
        print("REPO ERROR", r, repr(e))
for m in mods[code]:
    try:
        mod = importlib.import_module(m)
        print("MODULE", m, getattr(mod, "__version__", "?"), [n for n in dir(mod) if not n.startswith("_")][:80])
        for n in dir(mod):
            obj = getattr(mod, n)
            if inspect.isclass(obj) and n[0].isupper():
                try:
                    print("  ", n, inspect.signature(obj))
                    for meth in ("from_pretrained", "predict", "predict_quantiles", "forecast", "predict_df"):
                        if hasattr(obj, meth):
                            print("     .", meth, inspect.signature(getattr(obj, meth)))
                except (TypeError, ValueError):
                    pass
    except Exception as e:  # noqa: BLE001
        print("IMPORT ERROR", m, repr(e))
