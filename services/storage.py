"""
Supabase Storage helper — uploads/downloads company branding assets.
Falls back gracefully to local filesystem when SUPABASE_URL is not set.
"""
import os
import io
import requests

SUPABASE_URL = os.environ.get('SUPABASE_URL', '').strip()
SUPABASE_KEY = os.environ.get('SUPABASE_KEY', '').strip()
BUCKET       = 'hrms-assets'


def _headers(content_type='application/octet-stream'):
    return {
        'Authorization': f'Bearer {SUPABASE_KEY}',
        'apikey':        SUPABASE_KEY,
        'Content-Type':  content_type,
    }


def _use_supabase():
    return bool(SUPABASE_URL and SUPABASE_KEY)


def upload_file(file_bytes: bytes, storage_path: str, content_type: str = 'application/octet-stream') -> str:
    """
    Upload bytes to Supabase Storage.
    Returns the public URL on success, raises on failure.
    storage_path e.g. 'company/logo.png'
    """
    if not _use_supabase():
        raise RuntimeError('Supabase storage not configured')

    url = f'{SUPABASE_URL}/storage/v1/object/{BUCKET}/{storage_path}'
    # Upsert (overwrite if exists)
    r = requests.post(url, data=file_bytes,
                      headers={**_headers(content_type), 'x-upsert': 'true'})
    if r.status_code not in (200, 201):
        raise RuntimeError(f'Storage upload failed: {r.text}')
    return get_public_url(storage_path)


def get_public_url(storage_path: str) -> str:
    """Return the public URL for a stored file."""
    return f'{SUPABASE_URL}/storage/v1/object/public/{BUCKET}/{storage_path}'


def download_file(storage_path: str) -> bytes:
    """Download file bytes from Supabase Storage."""
    url = get_public_url(storage_path)
    r = requests.get(url, timeout=10)
    if r.status_code != 200:
        raise RuntimeError(f'Storage download failed: {r.status_code}')
    return r.content


def delete_file(storage_path: str):
    """Delete a file from Supabase Storage."""
    if not _use_supabase():
        return
    url = f'{SUPABASE_URL}/storage/v1/object/{BUCKET}'
    requests.delete(url, json={'prefixes': [storage_path]},
                    headers=_headers('application/json'))


def get_image_for_pdf(storage_path_or_url: str) -> bytes | None:
    """
    Fetch image bytes for PDF generation.
    Accepts either a storage key (company/logo.png) or a full URL.
    Returns None if not available.
    """
    if not storage_path_or_url:
        return None
    try:
        if storage_path_or_url.startswith('http'):
            r = requests.get(storage_path_or_url, timeout=10)
        else:
            r = requests.get(get_public_url(storage_path_or_url), timeout=10)
        if r.status_code == 200:
            return r.content
    except Exception:
        pass
    return None
