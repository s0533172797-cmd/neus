"""Check publisher access from the machine that will run the bot."""
from concurrent.futures import ThreadPoolExecutor
import sys

from news_bot import config
from publishers import inspect_article, read_listing


def probe(source):
    try:
        stories, error, listing = read_listing(source)
        if error:
            return False, error
        reasons = []
        for story in stories[:6]:
            article, reason = inspect_article(source, story)
            if article and article.body:
                return True, f"{listing} | {len(stories)} links | article body: {len(article.body)} chars"
            reasons.append(reason or "empty body")
        return False, f"{listing} | no readable article in first {len(reasons)} candidates ({', '.join(reasons)})"
    except Exception as exc:
        return False, type(exc).__name__


if __name__ == "__main__":
    sources = config()["sources"]
    with ThreadPoolExecutor(max_workers=len(sources)) as executor:
        results = list(executor.map(probe, sources))
    for source, (passed, detail) in zip(sources, results):
        print(f"{'OK' if passed else 'FAIL'}  {source['id']}: {detail}")
    count = sum(passed for passed, _ in results)
    print(f"{count}/{len(sources)} sources returned full article text")
    sys.exit(0 if count == len(sources) else 1)
