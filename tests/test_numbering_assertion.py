"""The references of the file are the valid ones: the splitters count none, and
the file is read as a document and numbered by the one numbering of
pdf-to-markdown, which must give them back."""

import sys
import types
from pathlib import Path

import pytest
from pdf_to_markdown import ReferenceDisagreement, TokenizerData

# The splitter scripts live next to the tests' directory, not in a package
sys.path.insert(0, str(Path(__file__).parent.parent))
# yaml is only needed to read a manifest (not by the split functions)
sys.modules.setdefault("yaml", types.ModuleType("yaml"))

import _splitter_common
import split_by_sentences
from _page_markers import UnannotatedMarkdown

ANNOTATED = """\
# Book

## Chapter <!-- ref 1 -->

First sentence. <!-- ref 1:1.1 --> Second sentence. <!-- ref 1:1.2 -->
"""


@pytest.fixture
def manifest(tmp_path, monkeypatch):
    """Runs process_manifest on a markdown text, without the tokenizer data."""

    def no_data(language):
        raise AssertionError("the tokenizer data is not needed")

    monkeypatch.setattr(TokenizerData, "require", no_data)

    def process(markdown: str) -> list[dict]:
        (tmp_path / "book.md").write_text(markdown, encoding="utf-8")
        monkeypatch.setattr(
            _splitter_common,
            "load_manifest",
            lambda path: ({"markdown_file": "book.md", "slug": "book"}, tmp_path),
        )
        return _splitter_common.process_manifest("manifest.yaml", split_by_sentences.split)

    return process


def test_an_annotated_file_is_split_by_the_references_it_wrote(manifest):
    chunks = manifest(ANNOTATED)
    assert [chunk["metadata"]["reference"] for chunk in chunks] == ["1:1.1", "1:1.2"]


def test_references_that_the_numbering_does_not_give_back_are_refused(manifest):
    wrong = ANNOTATED.replace("ref 1:1.2", "ref 1:1.3")
    with pytest.raises(ReferenceDisagreement):
        manifest(wrong)


def test_a_file_without_references_is_refused_without_a_tokenizer(manifest):
    with pytest.raises(UnannotatedMarkdown):
        manifest("# Book\n\n## Chapter <!-- ref 1 -->\n\nOne. Two.\n")
