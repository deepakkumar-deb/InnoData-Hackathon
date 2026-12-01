# Feature: `IPNetwork` Parameter Type (`click.IPNetwork`)

## Goal
Introduce a built-in `IPNetwork` `ParamType` in `click.types` (and re-export it at top-level `click.IPNetwork`) for parsing and validating IPv4/IPv6 CIDR networks using Python's standard `ipaddress` library.

## Requirements
1. **Class Definition & Exports (`click.types.IPNetwork`, `click.IPNetwork`)**:
   - Create `class IPNetwork(ParamType[ipaddress.IPv4Network | ipaddress.IPv6Network])` in `src/click/types.py`.
   - Re-export `IPNetwork` from `src/click/__init__.py`.
   - **Important import constraint:** Keep `click` lightweight at import time—import `ipaddress` lazily (inside `convert()` and/or under `if t.TYPE_CHECKING:`), **not** as a top-level runtime import in `click/types.py`.
2. **Initialization & Configuration**:
   - Signature: `def __init__(self, version: t.Literal[4, 6] | None = None, strict: bool = False) -> None`
   - Validate `version`: if `version not in (None, 4, 6)`, raise `ValueError`.
   - Store `self.version = version` and `self.strict = strict`.
   - Class attribute `name = "cidr"`.
3. **Metavar, `to_info_dict`, and `__repr__`**:
   - `get_metavar(self, param: Parameter, ctx: Context) -> str`:
     - Return `"IPv4_CIDR"` when `self.version == 4`, `"IPv6_CIDR"` when `self.version == 6`, and `"CIDR"` when `self.version is None`.
   - `to_info_dict(self) -> dict[str, t.Any]`:
     - Return `{"version": self.version, "strict": self.strict, **super().to_info_dict()}`.
   - `__repr__(self) -> str`:
     - Return `"IPNetwork()"` when default, or include configured non-default args cleanly (e.g., `f"IPNetwork(version={self.version!r}, strict={self.strict!r})"`).
4. **Conversion & Validation (`convert`)**:
   - Accept either an already-instantiated `ipaddress.IPv4Network` / `ipaddress.IPv6Network` or a `str` (strip surrounding whitespace before parsing).
   - When `self.version == 4`, parse with `ipaddress.IPv4Network(value, strict=self.strict)` (and reject `IPv6Network` instances via `self.fail(...)`).
   - When `self.version == 6`, parse with `ipaddress.IPv6Network(value, strict=self.strict)` (and reject `IPv4Network` instances via `self.fail(...)`).
   - When `self.version is None`, parse with `ipaddress.ip_network(value, strict=self.strict)`.
   - On `ValueError` or `TypeError` (or version mismatch), call `self.fail(...)` with a clear error message mentioning the invalid value.
