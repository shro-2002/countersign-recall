"""Finding a withdrawn number in authorised repositories, and writing the approved text back."""

import os
import subprocess
from pathlib import Path

import pytest

from countersign import working_copies as wc
from countersign.documents import digest

NUMBER = "CVE-2099-0001"


def commit(repo: Path, files: dict[str, str], date: str = "2099-01-01T00:00:00+00:00") -> None:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", *who, "commit", "-qm", "x"], cwd=repo, check=True, env={**os.environ, "GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date})


@pytest.fixture
def repo(tmp_path) -> Path:
    repo = tmp_path / "team"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    commit(repo, {"a/skill.md": "## Setup\n", "deps.yaml": "x\n"}, "2098-01-01T00:00:00+00:00")
    commit(repo, {"a/skill.md": f"## Setup\n\nWait for {NUMBER.lower()}\n", "deps.yaml": f"ignore: {NUMBER}\n", "other.md": "uses libfoo\n", "none.md": "nothing\n"})
    return repo


def found(repo: Path) -> dict:
    return wc.discover([repo], [NUMBER, NUMBER.lower()], "example.com/x/libfoo")


def test_documents_other_files_and_mentions_are_told_apart(repo):
    scope = found(repo)
    assert [d["path"] for d in scope["documents"]] == ["a/skill.md"]
    assert scope["elsewhere"] == [{"repository": "team", "path": "deps.yaml"}] and [p["path"] for p in scope["package_only"]] == ["other.md"]


def test_the_exposure_starts_with_the_commit_that_brought_the_number(repo):
    assert found(repo)["documents"][0]["first_seen"].startswith("2099-01-01")


def test_a_link_out_of_the_repository_is_not_followed(repo, tmp_path):
    (tmp_path / "outside.md").write_text(NUMBER)
    (repo / "link.md").symlink_to(tmp_path / "outside.md")
    commit(repo, {})
    scope = found(repo)
    assert scope["not_read"] == 1 and len(scope["documents"]) == 1


def test_a_folder_inside_a_repository_is_refused(repo):
    with pytest.raises(ValueError, match="top folder"):
        wc.discover([repo / "a"], [NUMBER])


@pytest.mark.parametrize("text, is_secret", [("password: ${env:KAFKA_PASSWORD}", False), ("api_key: abcd1234efgh", True), ("mail a@example.com", False),
                                             ("https://user:hunter22@host", True), ("sk-abcdefghijkl", True), ("token: <your token>", False)])
def test_only_values_count_as_credentials(text, is_secret):
    assert wc.holds_secret(text) is is_secret


def test_the_approved_text_is_written_once_and_only_there(repo):
    scope = found(repo)
    (d,), before = scope["documents"], (repo / "deps.yaml").read_bytes()
    os.chmod(repo / d["path"], 0o640)
    new = {d["name"]: "## Setup\n\nWithdrawn.\n"}
    assert [r["result"] for r in wc.apply([repo], [d], new)] == ["written"]
    assert (repo / d["path"]).read_text() == new[d["name"]] and (repo / d["path"]).stat().st_mode & 0o777 == 0o640
    assert [r["result"] for r in wc.apply([repo], [d], new)] == ["already applied"]
    assert (repo / "deps.yaml").read_bytes() == before
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True, check=True).stdout.split("\n")
    assert changed == [" M a/skill.md", ""]


def test_a_file_edited_since_the_review_is_left_alone(repo):
    (d,) = found(repo)["documents"]
    (repo / d["path"]).write_text("somebody's newer text")
    (row,) = wc.apply([repo], [d], {d["name"]: "approved"})
    assert row["result"].startswith("NOT WRITTEN") and (repo / d["path"]).read_text() == "somebody's newer text"


def test_a_file_that_became_a_link_is_left_alone(repo, tmp_path):
    (d,) = found(repo)["documents"]
    target = tmp_path / "outside.md"
    target.write_bytes((repo / d["path"]).read_bytes())
    (repo / d["path"]).unlink()
    (repo / d["path"]).symlink_to(target)
    (row,) = wc.apply([repo], [d], {d["name"]: "approved"})
    assert row["result"].startswith("NOT WRITTEN") and digest(target.read_text()) == d["sha256"]


def test_reading_stops_if_a_file_changed(repo):
    documents = found(repo)["documents"]
    (repo / "a/skill.md").write_text("new")
    with pytest.raises(ValueError, match="changed since"):
        wc.read([repo], documents)


def test_two_paths_never_share_a_name(repo):
    commit(repo, {"a/b.md": f"{NUMBER} first\n", "a__b.md": f"{NUMBER} second\n", "x.mdc": f"{NUMBER} third\n", "x.mdc.md": f"{NUMBER} fourth\n"})
    documents = found(repo)["documents"]
    assert len({d["name"].casefold() for d in documents}) == len(documents) == 5
    assert {r["result"] for r in wc.apply([repo], documents, wc.read([repo], documents))} == {"unchanged"}


def test_a_name_holds_no_control_characters(repo):
    commit(repo, {"a\x1b[8m.md": f"{NUMBER}\n"})
    assert all(d["name"].isprintable() for d in found(repo)["documents"])


@pytest.mark.parametrize("text", ["password: P@ssw0rd12345", "password=P@ss.w0rd123", "password: Sup3rS3cret@prod.example", "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA", "DB_PASS=Zk39dkq02kfj",
                                  "key AIza" + "Sy1234567890abcdefghijklmnopqrstuv", "eyJ" + "hbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abcDEF123456"])
def test_common_credentials_are_recognised(text):
    assert wc.holds_secret(text)


def test_an_ordinary_sentence_is_not_a_credential():
    assert not wc.holds_secret("All checks pass: 96 tests. Contact the token team, ops@example.com, about the secret store.")


def test_a_repository_without_a_commit_has_no_history_to_show(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.md").write_text(NUMBER)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert [d["first_seen"] for d in found(tmp_path)["documents"]] == [None]


@pytest.mark.parametrize("text", ["password: P@$$w0rd12345", "api_key: abcd{1234efgh5678", "https://admin:S3cr$tPassw0rd@db.example/x", "password: ${env:DB}realPart12345", "password: ${VAR:-Sup3rS3cret99}",
                                  "password: $ecretPassw0rd", "api_key: {{'Sup3rS3cret99'}}", "password=Sup3rS3cret99:x1", "password: <Sup3rS3cret99>"])
def test_a_credential_with_a_placeholder_character_in_it_is_still_one(text):
    assert wc.holds_secret(text)


@pytest.mark.parametrize("text", ["token: ${env:API_TOKEN}", 'password: "$DB_PASSWORD"', "api_key: {{ vault.api_key }}", "Authorization: Bearer ${env:API_TOKEN}",
                                  "api_key: <your-api-key-here>", "https://user:${env:PASSWORD}@db.example/x", "https://user:<password>@db.example/x"])
def test_the_name_of_a_variable_is_not_a_credential(text):
    assert not wc.holds_secret(text)


def test_reading_a_repository_never_starts_a_download(repo, monkeypatch):
    seen = {}
    run = subprocess.run

    def watched(*args, **options):
        seen.update(options.get("env") or {})
        return run(*args, **options)
    monkeypatch.setattr(wc.subprocess, "run", watched)
    found(repo)
    assert (seen["GIT_NO_LAZY_FETCH"], seen["GIT_ALLOW_PROTOCOL"], seen["GIT_TERMINAL_PROMPT"]) == ("1", "", "0")


@pytest.mark.parametrize("form", ["password: {}", "password={}", '"api_key": "{}"', "DB_PASS={}", "token = '{}'", "Authorization: Bearer {}", "Bearer {}", "https://user:{}@db.example/x"])
@pytest.mark.parametrize("value", ["Zk39dkq02kfjA1", "Zk39dkq02kfjA1=", "Zk39dkq02kfjA1==", "Zk39=dkq02kfjA1", "Zk39dkq02+kfjA1", "Zk39-dkq02.kfjA1"])
def test_a_real_value_is_recognised_in_every_common_form(form, value):
    assert wc.holds_secret(form.format(value))


@pytest.mark.parametrize("value", ["Zk39:dkq02kfjA1", "Zk39dkq02kfjA1:", ":Zk39dkq02kfjA1", "=:=Zk39dkq02kfjA1"])
@pytest.mark.parametrize("form", ["password: {}", "password={}", "DB_PASS={}", "https://user:{}@db.example/x"])
def test_a_separator_inside_the_value_hides_nothing(form, value):
    assert wc.holds_secret(form.format(value))
