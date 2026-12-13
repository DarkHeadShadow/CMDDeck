"""Forrásfeldolgozás: dekódolás, megjelenítési másolat, szakaszok, kapcsolók."""

from cmddeck import parsing


def test_utf16_bom_from_powershell_51():
    text, encoding = parsing.decode("Get-Disk – lemez".encode("utf-16"))
    assert (text, encoding) == ("Get-Disk – lemez", "utf-16")


def test_cmd_codepage_is_used_when_declared():
    text, encoding = parsing.decode("Kötet".encode("cp852"), "cp852")
    assert (text, encoding) == ("Kötet", "cp852")


def test_invalid_utf8_falls_back_without_error():
    assert parsing.decode(b"caf\xe9") == ("café", "cp1252")


def test_display_copy_strips_terminal_codes_but_keeps_html_text():
    raw = "\x1b[1mNAME\x1b[0m\nB\bBo\bol\bld <script>x</script>\r\n"
    assert parsing.display_copy(raw) == "NAME\nBold <script>x</script>\n"


def test_sections():
    sections = parsing.split_sections("intro\nNAME\n  lsblk\nEXIT STATUS\n  0 ok\n")
    assert [(s.name, s.start_line) for s in sections] == [("PREAMBLE", 1), ("NAME", 2), ("EXIT STATUS", 4)]


def test_posix_options_keep_case():
    text = " -h, --help           display this help\n -H, --list-columns  list columns\n -o, --output <list>  columns\n"
    options = parsing.parse_options(text, "program_help")
    assert [(o.short_form, o.long_form, o.value_type) for o in options] == [
        ("-h", "--help", None), ("-H", "--list-columns", None), ("-o", "--output", "list")]


def test_man_option_description_from_next_paragraph():
    text = "       -a, --all\n           Also list empty devices.\n\n       -f, --fs\n           Filesystems.\n"
    assert [o.desc_en for o in parsing.parse_options(text, "man")] == ["Also list empty devices.", "Filesystems."]


def test_powershell_parameters():
    text = "PARAMETERS\n    -Number <UInt32[]>\n        Disk numbers.\n\n    -AsJob\n        Background.\n"
    options = parsing.parse_options(text, "ps_get_help")
    assert [(o.long_form, o.value_type, o.desc_en) for o in options] == [
        ("-Number", "UInt32[]", "Disk numbers."), ("-AsJob", None, "Background.")]
