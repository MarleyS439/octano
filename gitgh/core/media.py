"""Downloads temporários e abertos seguros de imagens e vídeos.

Este módulo aceita apenas redes HTTP(S), formatos raster conhecidos e vídeos
com MIME explícito. Arquivos permanecem em um diretório temporário privado e
são excluídos ao encerrar o processo.
"""
from __future__ import annotations

import atexit
import mimetypes
import os
import secrets
import shutil
import socket
import ipaddress
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

_ALLOWED_IMAGE = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
_ALLOWED_VIDEO = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}
_ALLOWED = {**_ALLOWED_IMAGE, **_ALLOWED_VIDEO}
_MAX_BYTES = 25 * 1024 * 1024

_root: Optional[Path] = None
_created: list[Path] = []


class UnsafeMediaError(RuntimeError):
    """Indica que a mídia não atende às regras de segurança."""


def _root_dir() -> Path:
    """Devolve o diretório temporário privado desta execução."""
    global _root
    if _root is None:
        base = Path(tempfile.gettempdir())
        _root = Path(tempfile.mkdtemp(prefix="octano-media-", dir=base))
        try:
            os.chmod(_root, 0o700)
        except OSError:
            pass
        atexit.register(cleanup)
    return _root


def cleanup() -> None:
    """Remove arquivos temporários e o diretório privado."""
    global _root
    for path in list(_created):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    _created.clear()
    if _root is not None:
        try:
            shutil.rmtree(_root, ignore_errors=True)
        except OSError:
            pass
        _root = None


def _host_is_public(hostname: str) -> bool:
    """Resolve o hostname e rejeita IPs privados, loopback ou locais."""
    try:
        ip = ipaddress.ip_address(hostname)
        addresses = [ip]
    except ValueError:
        try:
            records = socket.getaddrinfo(hostname, None)
        except socket.gaierror:
            return False
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except ValueError:
                continue
    if not addresses:
        return False
    return all(
        address.is_global
        and not address.is_multicast
        and not address.is_reserved
        and not address.is_loopback
        and not address.is_link_local
        for address in addresses
    )


def validate_url(url: str) -> str:
    """Aceita apenas URLs HTTP(S) absolutas em hosts públicos nomeados."""
    parsed = urllib.parse.urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnsafeMediaError("A mídia precisa usar uma URL HTTP(S).")
    if parsed.username or parsed.password:
        raise UnsafeMediaError("URLs com credenciais embutidas não são aceitas.")
    if not _host_is_public(parsed.hostname):
        raise UnsafeMediaError("A mídia não pode apontar para rede privada ou loopback.")
    return parsed.geturl()


def kind_for(url: str, content_type: str = "") -> tuple[str, str]:
    """Identifica a mídia permitida pelo MIME e pela extensão da URL."""
    mime = (content_type or "").split(";", 1)[0].strip().lower()
    if mime not in _ALLOWED:
        suffix = mimetypes.guess_type(urllib.parse.urlparse(url).path)[0]
        if suffix not in _ALLOWED:
            raise UnsafeMediaError("Formato não permitido. Aceitos: PNG, JPEG, GIF, WebP, MP4 e WebM.")
        mime = suffix
    return ("image" if mime in _ALLOWED_IMAGE else "video", _ALLOWED[mime])


def _detect_magic(path: Path) -> Optional[str]:
    """Detecta o formato real pelas assinaturas iniciais do arquivo."""
    try:
        head = path.read_bytes()[:32]
    except OSError:
        return None
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "image/webp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"isom", b"mp41", b"mp42", b"avc1", b"M4V "):
            return "video/mp4"

    if head.startswith(b"\x1aE\xdf\xa3"):
        return "video/webm"
    return None


def download(url: str) -> tuple[Path, str, str]:
    """Baixa uma mídia confirmada para o diretório temporário privado.

    Returns:
        Tupla com `Path`, categoria (`image` ou `video`) e MIME detectado.

    Raises:
        `UnsafeMediaError`: Quando URL, tamanho ou formato não são seguros.
    """
    url = validate_url(url)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise UnsafeMediaError("Redirecionamentos não são permitidos neste download.")

    opener = urllib.request.build_opener(NoRedirect)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Octano/1.1 (media preview)", "Accept": "image/png,image/jpeg,image/gif,image/webp,video/mp4,video/webm"},
        method="GET",
    )
    try:
        response = opener.open(request, timeout=20)
    except Exception as exc:
        raise UnsafeMediaError(f"Não foi possível baixar a mídia: {exc}") from exc

    try:
        content_type = response.headers.get_content_type().lower()
        length = response.headers.get("Content-Length")
        if length:
            try:
                if int(length) > _MAX_BYTES:
                    raise UnsafeMediaError("A mídia excede o limite seguro de 25 MB.")
            except ValueError:
                pass

        kind, suffix = kind_for(url, content_type)
        name = f"octano-{secrets.token_hex(12)}{suffix}"
        path = _root_dir() / name
        written = 0
        with open(path, "xb") as output:
            os.chmod(path, 0o600)
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > _MAX_BYTES:
                    path.unlink(missing_ok=True)
                    raise UnsafeMediaError("A mídia excede o limite seguro de 25 MB.")
                output.write(chunk)

        real_mime = _detect_magic(path)
        if real_mime not in _ALLOWED:
            path.unlink(missing_ok=True)
            raise UnsafeMediaError("O conteúdo não corresponde a uma imagem ou vídeo permitido.")

        if content_type not in ("application/octet-stream", "") and content_type != real_mime:
            path.unlink(missing_ok=True)
            raise UnsafeMediaError("O MIME declarado não corresponde ao conteúdo recebido.")

        kind = "image" if real_mime in _ALLOWED_IMAGE else "video"
        _created.append(path)
        return path, kind, real_mime
    finally:
        response.close()
