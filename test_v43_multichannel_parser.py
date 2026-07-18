from pocketmon_v41_secure import SerialReaderThread


def main():
    parse = SerialReaderThread._parse_pocket_line
    legacy = SerialReaderThread._looks_like_legacy_frame
    assert parse(None, "100,200,36.5,10,20") == [100.0, 200.0, 36.5, 10.0, 20.0]
    assert legacy(None, [100.0, 200.0, 36.5, 10.0, 20.0])
    assert legacy(None, [101.0, 102.0, 103.0, 104.0, 105.0])
    assert parse(None, "101,102,103,104,105,106,107,108") == [
        101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0, 108.0
    ]
    try:
        parse(None, "")
    except ValueError:
        pass
    else:
        raise AssertionError("empty frame should fail")


if __name__ == "__main__":
    main()
    print("OK")
