"""Validate v099 against the immutable v097 parent."""
import json
from pathlib import Path
from .review_v097 import load_revision as load_base
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data_revision_v099'
PARENT=ROOT/'archive'/'data_revision_v097'
def load_revision():
    return load_base(DATA,PARENT)
if __name__=='__main__':
    manifest,ontology,graph=load_revision()
    print(json.dumps({'status':manifest['status'],'counts':manifest['counts'],'predicates':len(ontology.predicates),'implications':len(ontology.rules),'graph':graph.stats()},indent=2))
