"""Split a markdown document into one JSON chunk per sentence.

Paragraph structure is resolved with markdown-it-py (same approach as the other
splitters). The sentences are those that the converter referenced: each ends where
a reference comment of the annotated markdown of pdf-to-markdown stands. Nothing is
counted here (no sentence tokenizer, no paragraph or sentence number): the
reference of a chunk is the one that the file wrote. A text without a reference
comment is refused (UnannotatedMarkdown).

Each sentence carries header hierarchy (h1/h2/h3) and its reference (see below).

A paragraph that belongs to a markdown blockquote ("> ...") is a paragraph like
the others, its sentences being flagged with is_blockquote. With
exclude_blockquotes it produces no chunk.

When the markdown holds page markers (see _page_markers.py) each sentence also
carries the page where it starts, as the page and pdf_page metadata. The page
markers are not part of page_content: a sentence stays a literal part of the
markdown.

Each sentence carries the reference of the converter's comment that ends it, as
the reference metadata. The comments are not part of page_content either. The
number of an item of a list is no chunk (it is no text of the item), but its
number is counted by the converter: the references of the sentences that follow
are the ones of the file.
"""
from markdown_it import MarkdownIt

from _page_markers import PageMarkers, PageTracker
from _splitter_common import blockquote_depth_change, run

_MODALITY = "Sentences"


def split(markdown_text: str, metadata_base: dict,
          exclude_blockquotes: bool = False) -> list[dict]:
    tokens = MarkdownIt().parse(PageMarkers.prepared(markdown_text))
    chunks = []
    headers: dict[int, str] = {}
    blockquote_depth = 0
    pages = PageTracker()

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        blockquote_depth += blockquote_depth_change(tok.type)
        if tok.type == "html_block":
            pages.observe(tok)
            i += 1
        elif tok.type == "heading_open":
            level = int(tok.tag[1])
            headers[level] = PageMarkers.strip_comments(tokens[i + 1].content)
            for deeper in [k for k in headers if k > level]:
                del headers[deeper]
            i += 3
        elif tok.type == "paragraph_open":
            is_blockquote = blockquote_depth > 0
            # The markers of an excluded blockquote still change the page
            paragraph = pages.read_paragraph(tokens[i + 1].content)
            if is_blockquote and exclude_blockquotes:
                i += 3
                continue
            for sentence, sentence_start, reference in paragraph.sentences():
                # The page is the one of the place where the sentence starts
                meta = {**metadata_base, **{f"h{k}": v for k, v in headers.items()},
                        "is_blockquote": is_blockquote,
                        **paragraph.metadata_of(reference),
                        **paragraph.page_at(sentence_start)}
                chunks.append({"__document__": True, "metadata": meta,
                                "page_content": sentence})
            i += 3
        else:
            i += 1

    return chunks


if __name__ == "__main__":
    run(split, _MODALITY, "Split markdown by sentence into LangChain Document JSON.")
