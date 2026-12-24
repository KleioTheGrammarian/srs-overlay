"""The words of a note on the graph: one that's clicked opens under the graph, as in the Notes tab (note_words.py)."""
from __future__ import annotations

import tkinter as tk

from scriptorium.lang.latin import LATIN_WORD
from scriptorium.notebook.layout import Piece
from scriptorium.ui.bookview import GREEK_WORD
from scriptorium.ui.graph.board import Board
from scriptorium.ui.note_words import LooseWords


class GraphWords(LooseWords):
    """The word that's open under the graph."""

    def __init__(self, page, board: Board, parent: tk.Frame, row: int):
        self.board = board
        self.place = ("", 0)                            # the node, and which paragraph of it
        super().__init__(page, parent, row)

    def _paragraph(self, node: str, piece: Piece, letter: int) -> tuple[str, int]:
        """The words of the paragraph a piece is from, and which letter of them is meant."""
        page = self.board.contents.ready(self.board.node(node))
        self.place = node, piece.block
        return page.texts[piece.block] if page is not None else piece.text, piece.start + letter

    @staticmethod
    def is_word(piece: Piece, letter: int, any_letters: bool = False) -> bool:
        """Whether a letter of a piece is in a Greek word, or a Latin one where it's in Latin (or with `any_letters`)."""
        latin = piece.latin or any_letters
        return piece.link is None and any(m.start() <= letter < m.end() for pattern in (GREEK_WORD, *[LATIN_WORD] * latin)
                                          for m in pattern.finditer(piece.text))

    def open_piece(self, node: str, piece: Piece, letter: int, path: str) -> bool:
        """Open the word at a letter of a piece. Whether there is one."""
        return self.open_in(*self._paragraph(node, piece, letter), path)

    def add_piece(self, m, node: str, piece: Piece, letter: int, path: str) -> bool:
        """Put what can be done with the word there in a menu, and open it. Whether there is one."""
        return self.add_word(m, *self._paragraph(node, piece, letter), path)

    def word_opened(self, words, start: int, end: int):
        """A word has been chosen: show its panel, and keep the word in view, as the graph has less room now."""
        super().word_opened(words, start, end)
        c = self.board.c
        c.update_idletasks()
        self.board.camera.size = max(50, c.winfo_width()), max(50, c.winfo_height())
        its = c.bbox("word")
        if its:
            self.board.show_place(*its)

    def _mark(self, tag: str, *ends: int):
        if tag == "word":
            self.board.mark_word((*self.place, *ends) if ends else None)
