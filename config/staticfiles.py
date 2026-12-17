from whitenoise.storage import CompressedManifestStaticFilesStorage


class TicketingStaticFilesStorage(CompressedManifestStaticFilesStorage):
    # Django Daisy 2.2.1 ships these Tom Select assets without their source maps.
    _missing_source_maps = {
        "admin/css/vendor/tom-select.css": "tom-select.css.map",
        "admin/js/vendor/tom-select.complete.min.js": "tom-select.complete.min.js.map",
    }

    def url_converter(self, name, hashed_files, template=None):
        convert = super().url_converter(name, hashed_files, template)
        source_map = self._missing_source_maps.get(name.replace("\\", "/"))
        if source_map is None:
            return convert

        def convert_vendor_url(match):
            if "sourceMappingURL=" in match.group("matched") and match.group("url").strip() == source_map:
                return ""
            return convert(match)

        return convert_vendor_url
