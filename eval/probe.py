import sys

from app.config import settings
from app.retrieval import Retriever


def main() -> None:
    args = sys.argv[1:]
    target = None
    if "--articulo" in args:  # formato "AI Act:99"
        i = args.index("--articulo")
        target = args[i + 1].split(":")
        del args[i : i + 2]
    question = " ".join(args) or input("Pregunta: ")

    retriever = Retriever(settings)
    hits = retriever.search(question, len(retriever.chunks))
    for rank, hit in enumerate(hits, start=1):
        c = hit.chunk
        is_target = target and (c["regulation_name"], c["article"]) == tuple(target)
        if rank <= 10 or is_target:
            mark = "  <-- objetivo" if is_target else ""
            print(
                f"{rank:>3}. {hit.score:.3f} | {c['regulation_name']} art. {c['article']:<3} "
                f"(parte {c['part']}) | {c['article_title'][:50]}{mark}"
            )


if __name__ == "__main__":
    main()
