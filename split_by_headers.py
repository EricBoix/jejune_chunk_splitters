"""Split a markdown document into one JSON chunk per header section.

Each chunk's page_content is the concatenated text of all paragraphs inside
one header section. Header hierarchy (h1/h2/h3) is tracked in metadata and
reset when a heading of equal or higher level is encountered.
Headers inside fenced code blocks are ignored (they appear as 'fence' tokens,
not 'heading_open' tokens in the markdown-it token stream).

The paragraphs of a markdown blockquote ("> ...") are paragraphs like the others
(a section chunk does not tell them apart). With exclude_blockquotes they are
left out of the section text.

When the markdown holds page markers (see _page_markers.py) each section also
carries the page where it starts (the one of its header), as the page and
pdf_page metadata. The page markers are not part of page_content.

A section carries the reference that the comment of its header tells, as the
reference metadata (the sub-chapter). The comments are not part of page_content
either. A header (but the title of the document) or a paragraph without a
reference comment is refused (UnannotatedMarkdown).
"""
from markdown_it import MarkdownIt

from _page_markers import (
    PageMarkers,
    PageTracker,
    ParagraphPages,
    UnannotatedMarkdown,
)
from _splitter_common import blockquote_depth_change, run

_MODALITY = "Headers"


def split(markdown_text: str, metadata_base: dict,
          exclude_blockquotes: bool = False) -> list[dict]:
    tokens = MarkdownIt().parse(PageMarkers.prepared(markdown_text))
    chunks = []
    headers: dict[int, str] = {}
    paragraphs: list[str] = []
    blockquote_depth = 0
    pages = PageTracker()
    # The page where the section starts: the one of its header (or, for the
    # text standing before the first header, the one of its first paragraph)
    section_page: dict | None = None
    # The reference metadata of the sub-chapter, from the comment of its header
    section_reference: dict = {}

    def flush() -> None:
        nonlocal section_page, section_reference
        if not paragraphs:
            return
        meta = {**metadata_base, **{f"h{k}": v for k, v in headers.items()},
                **section_reference, **(section_page or {})}
        chunks.append({"__document__": True, "metadata": meta,
                        "page_content": "\n\n".join(paragraphs)})
        paragraphs.clear()
        section_page = None
        section_reference = {}

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        blockquote_depth += blockquote_depth_change(tok.type)
        if tok.type == "html_block":
            pages.observe(tok)
            i += 1
        elif tok.type == "heading_open":
            flush()
            level = int(tok.tag[1])
            headers[level] = PageMarkers.strip_comments(tokens[i + 1].content)
            for deeper in [k for k in headers if k > level]:
                del headers[deeper]
            section_page = dict(pages.page)
            header_reference = PageMarkers.reference_of_header(tokens[i + 1].content)
            # The title of the document (level 1) has no reference: it is no
            # sub-chapter
            if header_reference is None and level > 1:
                raise UnannotatedMarkdown(tokens[i + 1].content)
            section_reference = ParagraphPages.metadata_of(header_reference)
            i += 3
        elif tok.type == "paragraph_open":
            # The markers of an excluded blockquote still change the page
            paragraph = pages.read_paragraph(tokens[i + 1].content)
            # A paragraph without a reference is refused, whatever the chunk
            paragraph.sentences()
            if section_page is None:
                section_page = paragraph.start_page
            if not (exclude_blockquotes and blockquote_depth > 0):
                paragraphs.append(paragraph.text)
            i += 3
        else:
            i += 1

    flush()
    return chunks


if __name__ == "__main__":
    run(split, _MODALITY, "Split markdown by header sections into LangChain Document JSON.")
