"""Page markers of the markdown that pdf-to-markdown writes.

A page marker is an html comment, e.g.

    <!-- page reader=iv pdf=4 -->

that stands before the first text of a page (see PageMarker in the
pdf-to-markdown package, that writes it):

- reader is the number printed on the page (percent encoded): an integer, or
  whatever the book prints ("Cover", a roman numeral...);
- pdf is the page as a PDF viewer numbers it: the first page is 1.

Between two blocks (paragraphs, tables, headings, headers) the marker is a block
of its own (an 'html_block' token of markdown-it). Within a paragraph it stands
inline, glued by a single space to the end of the previous sentence: removing
" <marker>" gives back the text of the paragraph without markers. A sentence
belongs to the page where it starts.

pdf-to-markdown can instead write the marker within a paragraph on a line of its
own (a single newline on both sides, in a blockquote or a list item after the
prefix or indentation of the line): join_own_line turns it back into the inline
form before the markdown is parsed, so that the paragraph is not cut in two.

The chunks carry the page as the "page" (reader) and "pdf_page" metadata. A
markdown without markers gives chunks without them.

The annotated markdown of pdf-to-markdown also holds the reference comments, e.g.

    It is calm. <!-- ref 3.2:5.1 -->

(see ReferenceComment in the pdf-to-markdown package, that writes and reads it).
A sentence is followed by the comment of its reference, glued by a single space
as a page marker is, and a header by that of its sub-chapter: they are read
here, with the page markers, and never reach the text of a chunk. The chunks
carry the reference as the "reference" metadata (the text of a
PositionalReference); a markdown without reference comments gives chunks
without it.

The converter notes (see ConverterNote) that stand on a line of their own within
a paragraph (a running header dropped at a page break) would cut the paragraph
in two for markdown-it: they are taken out before the markdown is parsed, so that
the paragraph stays one chunk and the note is not in its text. The notes glued
to a sentence (a dropped footnote mark) are taken out of the text of the chunks
the same way: the text of a chunk is the text of the clean markdown.
"""
import re
from dataclasses import dataclass, field
from urllib.parse import unquote

from pdf_to_markdown import ConverterNote, PositionalReference, ReferenceComment


class PageMarkers:
    """Reading the page markers of a markdown text."""

    PATTERN = re.compile(r"<!-- page reader=(?P<reader>\S+) pdf=(?P<pdf>\d+) -->")
    # Inline, the marker is glued to the previous sentence by a single space
    INLINE = re.compile(r" ?" + PATTERN.pattern)
    # A converter note (a dropped footnote mark), glued to the sentence it follows
    NOTE = r"<!-- " + re.escape(ConverterNote.LABEL) + r":.*?-->"
    # Inline, a reference comment is glued the same way, and so is a note: the
    # three forms are read in one pass, so that the offsets are the ones of the
    # same text. A note that starts a line has no space before it: it takes the
    # one after it.
    INLINE_COMMENT = re.compile(
        r" ?(?:" + PATTERN.pattern + r"|" + ReferenceComment.PATTERN.pattern + r")"
        + r"| " + NOTE + r"|" + NOTE + r" ?"
    )
    HTML_COMMENT = re.compile(r"\s*<!--.*?-->")
    # A marker alone on a line, with text on the line before and the line after
    # (their blockquote prefix or list indentation is dropped with the newlines).
    # The line after must not start a block of its own (the next item of a list,
    # a header, a table row): the marker then stands between two blocks, not
    # within a paragraph, and joining it would merge the two.
    OWN_LINE = re.compile(
        r"(?<=\S)[ \t]*\n[ >\t]*("
        + PATTERN.pattern
        + r")[ \t]*\n[ >\t]*(?=\S)"
        + r"(?!(?:[-*+]|\d{1,9}[.)]|#{1,6})[ \t]|\|)"
    )

    # A converter note alone on a line, with text on the line before and on the
    # line after (as for OWN_LINE, the line after does not start a block of its own)
    OWN_LINE_NOTE = re.compile(
        r"(?<=\S)[ \t]*\n[ >\t]*<!-- "
        + re.escape(ConverterNote.LABEL)
        + r":.*?-->[ \t]*(?=\n[ >\t]*(?!(?:[-*+]|\d{1,9}[.)]|#{1,6})[ \t]|\|)\S)"
    )

    # A converter note that starts a line (after the prefix of a blockquote or of a
    # list item) and is followed by text: markdown-it reads the line as an html
    # block and loses that text with the note
    LINE_START_NOTE = re.compile(
        r"(?m)^([ \t>]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?)" + NOTE + r"[ \t]+(?=\S)"
    )

    # The comment of an item's number, right after the marker of a list item
    # ("1. <!-- ref 1:1.1 --> If those..."): the converter counts the number as
    # a sentence, and its comment follows it
    AFTER_ITEM_MARKER = re.compile(
        r"(?m)^([ \t>]*(?:[-*+]|\d{1,9}[.)])[ \t]+)"
        + ReferenceComment.PATTERN.pattern
        + r"[ \t]+(?=\S)"
    )

    @classmethod
    def prepared(cls, markdown_text: str) -> str:
        """The markdown as it is parsed: without the converter notes that stand
        on a line of their own within a paragraph, without the reference
        comment that follows the marker of a list item, without the note that
        starts a line of text, and with the page markers
        that stand on a line of their own written inline."""
        return cls.join_own_line(
            cls.without_item_marker_references(
                cls.LINE_START_NOTE.sub(r"\1", cls.OWN_LINE_NOTE.sub("", markdown_text))
            )
        )

    @classmethod
    def without_item_marker_references(cls, markdown_text: str) -> str:
        """The markdown without the reference comments that follow the marker
        of a list item and are followed by its text. They must go before the
        markdown is parsed: a line of an item that starts with a comment is an
        html block for markdown-it, and the text that follows the comment on
        that line is lost with it. The marker is not part of the text of the
        item, so is not the sentence that the comment refers to."""
        return cls.AFTER_ITEM_MARKER.sub(r"\1", markdown_text)

    @classmethod
    def join_own_line(cls, markdown_text: str) -> str:
        """The markdown with the markers that stand on a line of their own
        within a paragraph written inline (as between two sentences)."""
        return cls.OWN_LINE.sub(r" \1 ", markdown_text)

    @classmethod
    def metadata_of(cls, match: re.Match) -> dict:
        reader = unquote(match.group("reader"))
        return {
            "page": int(reader) if reader.isdigit() else reader,
            "pdf_page": int(match.group("pdf")),
        }

    @classmethod
    def parse_block(cls, text: str) -> dict | None:
        """The page of a block that is a marker, None for any other text."""
        match = cls.PATTERN.fullmatch(text.strip())
        return cls.metadata_of(match) if match else None

    @classmethod
    def strip_inline(cls, text: str) -> tuple[str, list[tuple[int, dict]]]:
        """The text without its inline markers, and for each marker the offset
        (in the text without markers) from which its page is the one."""
        stripped, markers, _ = cls.strip_inline_comments(text)
        return stripped, markers

    @classmethod
    def strip_inline_comments(
        cls, text: str
    ) -> tuple[str, list[tuple[int, dict]], list[tuple[int, PositionalReference]]]:
        """The text without its inline page markers, reference comments and
        converter notes, for each marker the offset (in the text without comments) from which its
        page is the one, and for each reference comment the offset (in the same
        text) where the sentence that it refers to ends."""
        parts = []
        markers = []
        references = []
        position = 0
        length = 0
        for match in cls.INLINE_COMMENT.finditer(text):
            parts.append(text[position : match.start()])
            length += match.start() - position
            if match.group("reader") is not None:
                markers.append((length, cls.metadata_of(match)))
            elif match.group("reference") is not None:
                # A text that is no reference (see ReferenceComment.parse) stays
                # unread: the comment is still taken out of the text
                reference = ReferenceComment.parse(match.group(0))
                if reference is not None:
                    references.append((length, reference))
            # (a converter note is only taken out of the text)
            position = match.end()
        parts.append(text[position:])
        return "".join(parts), markers, references

    @classmethod
    def reference_of_header(cls, content: str) -> PositionalReference | None:
        """The reference that the comment of a header tells, None when it has
        none (the content of its inline token)."""
        match = ReferenceComment.PATTERN.search(content)
        return ReferenceComment.parse(match.group(0)) if match else None

    @classmethod
    def strip_comments(cls, text: str) -> str:
        """The text without any html comment (e.g. in the title of a header the
        markdownlint comment that pdf-to-markdown may append)."""
        return cls.HTML_COMMENT.sub("", text)


@dataclass
class ParagraphPages:
    """A paragraph without its markers (nor its reference comments), and the pages
    that its text goes over."""

    text: str
    start_page: dict
    markers: list[tuple[int, dict]] = field(default_factory=list)
    # For each sentence that the converter referenced: the offset where it ends
    references: list[tuple[int, PositionalReference]] = field(default_factory=list)
    # The reference that a comment of its own, right before the block, told: the
    # one of a table (the converter writes no comment for its sentences)
    block_reference: PositionalReference | None = None

    @staticmethod
    def metadata_of(reference: PositionalReference | None) -> dict:
        """The metadata of a chunk that has this reference: none for None (a
        markdown without reference comments gives chunks without it)."""
        return {} if reference is None else {"reference": reference.text}

    # What may stand between the end of a sentence and its reference comment: the
    # comments of the converter that stay in the text (a dropped footnote mark)
    _ONLY_COMMENTS = re.compile(r"(?:\s*<!--.*?-->)*\s*")

    def reference_ending_at(self, offset: int) -> PositionalReference | None:
        """The reference of the sentence that ends at the given offset of the
        text, None when the converter wrote none for it. The comment of the
        reference may follow comments of the converter that are in the text."""
        return next(
            (
                reference
                for end, reference in self.references
                if end >= offset
                and self._ONLY_COMMENTS.fullmatch(self.text, offset, end)
            ),
            None,
        )

    @property
    def reference(self) -> PositionalReference | None:
        """The reference of the paragraph: the one that holds its first
        sentence (the converter writes none for a paragraph, see
        ReferenceComment), or the one that a comment of its own told."""
        if self.references:
            return self.references[0][1].parent()
        return self.block_reference

    def page_at(self, offset: int) -> dict:
        """The page of the text that starts at the given offset of the text."""
        page = self.start_page
        for marker_offset, marker_page in self.markers:
            if marker_offset > offset:
                break
            page = marker_page
        return page


class PageTracker:
    """The page of the text read last, while the tokens of a markdown go by."""

    def __init__(self) -> None:
        self.page: dict = {}
        # The reference told by a comment of its own, for the next paragraph
        self.next_block_reference: PositionalReference | None = None

    def observe(self, token) -> None:
        """A markdown-it token: a block that is a marker changes the page, a
        block that is a reference comment is the reference of the next one."""
        if token.type != "html_block":
            return
        page = PageMarkers.parse_block(token.content)
        if page is not None:
            self.page = page
        reference = ReferenceComment.parse(token.content)
        if reference is not None:
            self.next_block_reference = reference

    def read_paragraph(self, content: str) -> ParagraphPages:
        """A paragraph (the content of its inline token), read from the page
        that the previous text left off."""
        text, markers, references = PageMarkers.strip_inline_comments(content)
        paragraph = ParagraphPages(
            text, dict(self.page), markers, references, self.next_block_reference
        )
        self.next_block_reference = None
        if markers:
            self.page = markers[-1][1]
        return paragraph
