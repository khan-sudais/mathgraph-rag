"""Small offline illustration; not a benchmark, proof, or answer generator."""
from mathgraph.review_v099 import load_revision
from mathgraph.experiment_v099 import run

def main():
    manifest, ontology, graph = load_revision()
    print("MathGraph-RAG | v0.9.9 development demonstration")
    print("Records:", manifest["counts"]["records"])
    print("\nApplicability of Fermat's little theorem (encoded sufficient assumptions):")
    record = graph.records["NT-FERMAT"]
    base = {"integer_base": True, "modulus_gt_one": True,
            "base_modulus_coprime": True}
    for label, extra in (
        ("Prime modulus", {"prime_modulus": True}),
        ("Composite modulus", {"prime_modulus": False}),
        ("Primality unspecified", {}),
    ):
        facts = dict(base, **extra)
        decision = ontology.decide(record, facts)
        print(f"  {label}: {decision.status}")
        if decision.contradicted:
            print("    Contradicted:", ", ".join(decision.contradicted))
        if decision.unknown:
            print("    Unknown:", ", ".join(decision.unknown))
    question = "Simplify integer powers modulo 11 when the base and modulus are coprime."
    facts = dict(base, prime_modulus=True)
    result = run([{"query_id": "DEV98-CUSTOM", "text": question}],
                 ontology, graph, confirmed_facts=facts)
    print("\nIllustrative search:", question)
    for row in result["rows"]:
        if row["method"] == "bm25" and row["variant"] in ("global", "typed") and row["budget_per_lane"] == 10 and row["k_per_lane"] == 5:
            print(f"  {row['variant']}:")
            for lane in ("direct", "support"):
                for hit in row[f"{lane}_checked"][:5]:
                    sid = hit["statement_id"]
                    print(f"    {lane}: {sid} — {graph.records[sid]['title']} [{hit['scope']['status']}]")
    print("\nApplicability annotations are not relevance scores or mathematical proofs.")

if __name__ == "__main__":
    main()
