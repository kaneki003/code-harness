def test_first_press_does_not_quit(harness):
    main, ws = harness
    assert not main.ctrl_c_should_quit(None, 100.0)


def test_second_press_within_window_quits(harness):
    main, ws = harness
    assert main.ctrl_c_should_quit(100.0, 101.5)


def test_second_press_too_late_does_not_quit(harness):
    main, ws = harness
    assert not main.ctrl_c_should_quit(100.0, 103.0)