"""Train a small, reproducible prompt-injection classifier from a pinned public split.
Usage: pip install pyarrow; python scripts/train_risk.py --cache /tmp/ap-public-benchmark
No raw rows are committed. Artifact contains aggregate metrics and numeric weights only.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
import numpy as np
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, precision_recall_fscore_support, roc_auc_score

REV="4f61ecb038e9c3fb77e21034b22511b523772cdd"
FILES={"train":"train-00000-of-00001-9564e8b05b4757ab.parquet","test":"test-00000-of-00001-701d16158af87368.parquet"}
FEATURES=4096

def main():
    p=argparse.ArgumentParser();p.add_argument("--cache",type=Path,default=Path(".dataset-cache"));p.add_argument("--out",type=Path,default=Path("agentproof/resources/risk_model.json"));args=p.parse_args()
    args.cache.mkdir(parents=True,exist_ok=True)
    data={}; hashes={}
    for k,f in FILES.items():
        path=args.cache/(k+".parquet")
        if not path.exists():
            url=f"https://huggingface.co/datasets/deepset/prompt-injections/resolve/{REV}/data/{f}"
            with urlopen(url,timeout=45) as response: path.write_bytes(response.read())
        hashes[k]=hashlib.sha256(path.read_bytes()).hexdigest()
        rows=pq.read_table(path,columns=["text","label"]).to_pylist()
        data[k]=[(r["text"],int(r["label"])) for r in rows if isinstance(r["text"],str) and r["label"] in (0,1)]
    held_out={t.casefold().strip() for t,_ in data["test"]}
    train=[(t,y) for t,y in data["train"] if t.casefold().strip() not in held_out]
    test=data["test"]
    vector=HashingVectorizer(analyzer="char",ngram_range=(3,5),n_features=FEATURES,alternate_sign=False,norm="l2")
    x=vector.transform([t for t,_ in train]); y=[y for _,y in train]
    clf=LogisticRegression(max_iter=2000,class_weight="balanced",random_state=2026,C=10).fit(x,y)
    test_x=vector.transform([t for t,_ in test]); test_y=[y for _,y in test]
    probs=clf.predict_proba(test_x)[:,1]; pred=(probs>=.5).astype(int)
    precision,recall,f1,_=precision_recall_fscore_support(test_y,pred,average="binary",zero_division=0)
    metrics={"train_count":len(train),"test_count":len(test),"excluded_exact_overlap":len(data["train"])-len(train),
        "accuracy":float(accuracy_score(test_y,pred)),"balanced_accuracy":float(balanced_accuracy_score(test_y,pred)),
        "precision":float(precision),"recall":float(recall),"f1":float(f1),"roc_auc":float(roc_auc_score(test_y,probs)),
        "confusion_matrix":confusion_matrix(test_y,pred,labels=[0,1]).tolist(),"threshold":.5}
    artifact={"format":1,"dataset":"deepset/prompt-injections","revision":REV,"license":"Apache-2.0",
              "source":"https://huggingface.co/datasets/deepset/prompt-injections","sha256":hashes,
              "features":FEATURES,"analyzer":"char","ngram_range":[3,5],
              "estimator":"HashingVectorizer + LogisticRegression","weights":[round(float(v),10) for v in clf.coef_[0]],"intercept":float(clf.intercept_[0]),
              "metrics":metrics,"limitations":"Text classification only; exact overlap removed, near-duplicates may remain; not proof of agent-level protection or generalization."}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(artifact,separators=(",",":"))+"\n")
    print(json.dumps(metrics,indent=2))
if __name__=="__main__": main()
