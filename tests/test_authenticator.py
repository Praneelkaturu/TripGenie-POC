from auth.authenticator import check_password, login


def test_vijay_password_passes():
    assert check_password("vijay") is True


def test_password_is_case_sensitive():
    assert check_password("Vijay") is False


def test_empty_password_fails():
    assert check_password("") is False


def test_three_wrong_attempts_return_false():
    attempts = []
    passwords = iter(["wrong1", "wrong2", "wrong3"])

    result = login(
        record_attempt=attempts.append,
        failures_in_last_minutes=lambda minutes: 0,
        read_password=lambda prompt: next(passwords),
    )

    assert result is False
    assert attempts == [False, False, False]


def test_lockout_refuses_even_correct_password():
    attempts = []
    password_reader_called = []

    def fake_reader(prompt):
        password_reader_called.append(True)
        return "vijay"

    result = login(
        record_attempt=attempts.append,
        failures_in_last_minutes=lambda minutes: 3,
        read_password=fake_reader,
    )

    assert result is False
    assert attempts == []
    assert password_reader_called == []


def test_correct_password_after_one_failure_succeeds():
    attempts = []
    passwords = iter(["wrong", "vijay"])

    result = login(
        record_attempt=attempts.append,
        failures_in_last_minutes=lambda minutes: 1,
        read_password=lambda prompt: next(passwords),
    )

    assert result is True
    assert attempts == [False, True]


def test_wrong_password_tells_the_user(capsys):
    passwords = iter(["wrong1", "wrong2", "wrong3"])

    login(
        record_attempt=lambda success: None,
        failures_in_last_minutes=lambda minutes: 0,
        read_password=lambda prompt: next(passwords),
    )

    screen = capsys.readouterr().out
    assert "Wrong password (1/3)." in screen
    assert "Wrong password (3/3)." in screen


def test_lockout_tells_the_user(capsys):
    login(
        record_attempt=lambda success: None,
        failures_in_last_minutes=lambda minutes: 3,
        read_password=lambda prompt: "any password",
    )

    assert "Please wait 5 minutes" in capsys.readouterr().out
