"""Save a single Analysis page to the user's configured Downloads directory."""
import os
from pathlib import Path
import tempfile
import uuid


def downloads():
    if os.name!='nt':
        return Path.home()/'Downloads'
    import ctypes as ct
    # FOLDERID_Downloads follows redirection and localized display names.
    folder_id=uuid.UUID('374DE290-123F-4565-9164-39C4925E467B')
    guid=(ct.c_ubyte*16).from_buffer_copy(folder_id.bytes_le)
    result=ct.c_wchar_p()
    get=ct.windll.shell32.SHGetKnownFolderPath
    get.argtypes=[ct.c_void_p,ct.c_uint32,ct.c_void_p,ct.POINTER(ct.c_wchar_p)]
    get.restype=ct.c_long
    try:
        hr=get(ct.byref(guid),0,None,ct.byref(result))
        if hr or not result.value:
            raise OSError('Windows Downloads folder unavailable')
        return Path(result.value)
    finally:
        if result:ct.windll.ole32.CoTaskMemFree(ct.cast(result,ct.c_void_p))


def save(content,page,choose):
    """Call the Save As dialog only if the automatic export fails."""
    name=f'Analysis-Page-{page}-{uuid.uuid4().hex[:8]}.json'
    try:
        directory=downloads()
        directory.mkdir(parents=True,exist_ok=True)
        path=directory/name
        # Exclusive creation keeps earlier exports intact even if a name repeats.
        stream=path.open('x',encoding='utf8')
        try:
            with stream:stream.write(content)
        except OSError:
            path.unlink(missing_ok=True)
            raise
        return path
    except OSError:
        chosen=choose(name)
        if not chosen:return None
        path=Path(chosen)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            draft=Path(temp)/name
            draft.write_text(content,encoding='utf8')
            draft.replace(path)
        return path
