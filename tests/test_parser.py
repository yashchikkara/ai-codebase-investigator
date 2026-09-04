from analyzer.parser import parse_file


def test_python_parser_extracts_symbols(tmp_path):
    file_path = tmp_path / "sample.py"
    file_path.write_text(
        "import os\nfrom typing import Optional\n\n@decorator\nclass Example:\n    def method(self, value: int) -> int:\n        \"\"\"Example method.\"\"\"\n        return value\n\n\ndef helper(name: str) -> str:\n    return name\n",
        encoding="utf-8",
    )

    result = parse_file(str(file_path))

    assert result.parsed is True
    assert result.partial is False
    assert result.language == "Python"
    assert any(item.name == "Example" for item in result.classes)
    assert any(item.name == "helper" for item in result.functions)
    assert any(item.module == "os" for item in result.imports)
    assert any(item.module == "typing" for item in result.imports)


def test_python_parser_handles_malformed_file(tmp_path):
    file_path = tmp_path / "bad.py"
    file_path.write_text("def broken(:\n    pass\n", encoding="utf-8")

    result = parse_file(str(file_path))

    assert result.parsed is False
    assert result.partial is False
    assert result.errors
    assert result.language == "Python"
