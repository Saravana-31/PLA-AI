from collections.abc import Sequence
from typing import Protocol


class TokenizerEncoding(Protocol):
    ids: Sequence[int]
    offsets: Sequence[tuple[int, int]]


class TokenizerBackend(Protocol):
    def encode(self, text: str, *, add_special_tokens: bool = ...) -> TokenizerEncoding: ...


class Tokenizer(Protocol):
    backend_tokenizer: TokenizerBackend


def encode_without_length_warning(tokenizer: Tokenizer, text: str) -> TokenizerEncoding:
    return tokenizer.backend_tokenizer.encode(text, add_special_tokens=False)


def count_tokens_without_length_warning(tokenizer: Tokenizer, text: str) -> int:
    return len(encode_without_length_warning(tokenizer, text).ids)
