"""File types: every extension belongs to one category, and every category has its colour on the treemap."""

from __future__ import annotations

COLORS = {
    "video": "#ff2a3d",
    "images": "#f59e0b",
    "audio": "#ec4899",
    "documents": "#3b82f6",
    "archives": "#a855f7",
    "apps": "#22d3ee",
    "code": "#22c55e",
    "data": "#6366f1",
    "system": "#64748b",
    "other": "#8b8b95",
}
CATEGORIES = tuple(COLORS)

_EXTENSIONS = {
    "video": "mp4 mkv avi mov wmv webm flv m4v mpg mpeg ts m2ts 3gp vob",
    "images": "jpg jpeg png gif bmp webp tif tiff svg ico heic heif raw cr2 cr3 nef arw dng psd psb ai xcf kra "
              "dds tga exr hdr avif",
    "audio": "mp3 wav flac ogg m4a aac wma opus aiff aif mid midi flp als",
    "documents": "pdf doc docx xls xlsx ppt pptx txt md rtf odt ods odp csv epub mobi pages numbers key tex one",
    "archives": "zip rar 7z tar gz bz2 xz zst cab iso img dmg vhd vhdx vmdk vdi ova tgz jar",
    "apps": "exe msi dll so dylib app apk msix appx pkg deb rpm ocx pyd lib a node",
    "code": "py js ts tsx jsx c cpp cc h hpp cs java kt swift go rs rb php lua luau html css scss json xml yaml yml "
            "toml ini sql sh bat ps1 ipynb vue pyc pyi map",
    "data": "db sqlite sqlite3 pak vpk bin dat bundle assets ress rbxl rbxm uasset umap ucas utoc wad bsa ba2 rpf "
            "blend fbx obj glb gltf stl safetensors gguf onnx pt ckpt npy parquet pack idx mdb ldb bank",
    "system": "sys tmp temp log etl dmp evtx mui inf cat mum manifest pdb bak old cache pf edb lnk crdownload part",
}
# "ts" is listed twice: TypeScript files are far more common on a disk than MPEG transport streams.
BY_EXTENSION = {ext: name for name, exts in _EXTENSIONS.items() for ext in exts.split()}


def extension(name: str) -> str:
    """'Film.MKV' -> 'mkv'; no extension (or a dot file such as '.gitignore') -> ''."""
    dot = name.rfind(".")
    if dot <= 0 or len(name) - dot > 13:
        return ""
    return name[dot + 1:].lower()


def category(name: str) -> str:
    return BY_EXTENSION.get(extension(name), "other")
