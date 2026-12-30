class BlockManager:
    def __init__(self, num_blocks: int, block_size: int):
        pass

    def allocate(self, seq: str, tokens: list[int]) -> int:
        pass

    def append_token(self, seq: str, token: int) -> int:
        pass

    def free(self, seq: str) -> int:
        pass

    def block_table(self, seq: str) -> list[int]:
        pass

    def num_free(self) -> int:
        pass
