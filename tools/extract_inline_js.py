from html.parser import HTMLParser
from pathlib import Path
import sys


class InlineScriptExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._capture = False
        self._parts = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            attrs = dict(attrs)
            self._capture = "src" not in attrs
            self._parts = []

    def handle_data(self, data):
        if self._capture:
            self._parts.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._capture:
            self.scripts.append("".join(self._parts))
            self._capture = False


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: extract_inline_js.py INPUT.html OUTPUT.js")
    source = Path(sys.argv[1]).read_text(encoding="utf-8")
    parser = InlineScriptExtractor()
    parser.feed(source)
    if not parser.scripts:
        raise SystemExit("No inline JavaScript blocks found")
    Path(sys.argv[2]).write_text("\n".join(parser.scripts), encoding="utf-8")


if __name__ == "__main__":
    main()
