"""Create offline sources authorized by the real shared-image manifest."""
from pathlib import Path
from unittest.mock import patch


class RegisteredTestImages:
    def __init__(self, catalog, project="superwings12"):
        self.catalog = Path(catalog).resolve()
        self.directory = self.catalog / project / "Ai_Ct_image"
        self.directory.mkdir(parents=True, exist_ok=True)

    def add(self, name, *, color="red"):
        from PIL import Image
        from HMBImageAssetLibrary import _write_asset_manifest_record

        path = self.directory / name
        with Image.new("RGB", (32, 32), color) as frame:
            frame.save(path)
        _write_asset_manifest_record(self.directory, {
            "path": path.name, "asset_id": path.stem, "image_name": path.stem,
            "image_main_type": "Character", "image_sub_type": "Full Appearance",
        })
        return str(path)

    def active(self):
        import HMBImageAssetLibrary as registry

        return patch.object(registry, "PRODUCTION_PROJECTS_ROOT", str(self.catalog))
