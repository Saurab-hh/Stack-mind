import re
from dataclasses import dataclass
from urllib.parse import urlparse

_OWNER_REPO_SEGMENT_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")


class InvalidGitHubRepoError(ValueError):
    """Raised when a GitHub repository URL or slug is invalid or unsafe."""


@dataclass(frozen=True)
class ParsedGitHubRepo:
    """Validated canonical GitHub repository identity."""

    owner: str
    name: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"

    @property
    def clone_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}.git"

    @property
    def html_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}"


def parse_github_repo_input(raw_input: str) -> ParsedGitHubRepo:
    """Validate and normalize a GitHub URL or 'owner/repo' string.

    Rejects non-GitHub hosts, non-HTTPS schemes, embedded credentials,
    path traversal segments, and shell metacharacters.
    """
    value = raw_input.strip()
    if not value:
        raise InvalidGitHubRepoError("Repository URL or owner/repo must not be empty.")

    if any(ch in value for ch in ("\x00", "\n", "\r", ";", "&", "|", "$", "`", " ")):
        raise InvalidGitHubRepoError("Repository identifier contains disallowed characters.")

    if "://" in value:
        parsed = urlparse(value)
        if parsed.scheme != "https":
            raise InvalidGitHubRepoError("Only HTTPS GitHub URLs are permitted.")
        if parsed.username or parsed.password:
            raise InvalidGitHubRepoError("Embedded credentials in repository URL are not allowed.")
        if parsed.hostname not in {"github.com", "www.github.com"}:
            raise InvalidGitHubRepoError("Only github.com repositories are supported.")
        if parsed.query or parsed.fragment:
            raise InvalidGitHubRepoError("Query strings or fragments are not allowed in repo URL.")
        path = parsed.path.strip("/")
    else:
        path = value.strip("/")

    if path.endswith(".git"):
        path = path[:-4]

    parts = path.split("/")
    if len(parts) != 2:
        raise InvalidGitHubRepoError(
            "Repository must be in 'owner/repo' or 'https://github.com/owner/repo' format."
        )

    owner, name = parts
    if owner in {".", ".."} or name in {".", ".."}:
        raise InvalidGitHubRepoError("Path traversal segments are not allowed.")
    if ".." in owner or ".." in name:
        raise InvalidGitHubRepoError("Invalid consecutive dots in repository name.")
    if not _OWNER_REPO_SEGMENT_RE.match(owner) or not _OWNER_REPO_SEGMENT_RE.match(name):
        raise InvalidGitHubRepoError("Invalid GitHub owner or repository name format.")

    return ParsedGitHubRepo(owner=owner, name=name)
