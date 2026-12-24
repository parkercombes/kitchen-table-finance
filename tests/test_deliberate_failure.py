def test_deliberate_failure():
    raise AssertionError("proves that a failing check blocks a merge")
