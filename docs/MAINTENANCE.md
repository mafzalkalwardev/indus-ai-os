# Offline extensions and release maintenance

Stop the server before a maintenance write. Run the commands below with the prepared Python 3.12 environment. Pass `--home <portable-home>` before the command when selecting a different home.

```text
python -m indus.maintenance status
python -m indus.maintenance stage plugin <file.json> --sha256 <trusted-sha256>
python -m indus.maintenance activate plugin <trusted-sha256>
python -m indus.maintenance rollback plugin --id <plugin-id>

python -m indus.maintenance stage release <candidate.zip> --sha256 <trusted-sha256>
python -m indus.maintenance activate release <trusted-sha256>
python -m indus.maintenance start-active
python -m indus.maintenance rollback release

python -m indus.maintenance verify-model <manifest-model-id> --sha256 <trusted-sha256>
```

Get the expected SHA-256 from an independent trusted source and review the candidate before staging. A checksum proves integrity against the supplied digest. Distribution authenticity still depends on that source. A release manifest records its version, stable/beta/development channel, runtime API and SHA-256 for each payload file. The registry checks archive paths, rejects links and unlisted files, checks the staged tree again before launch and requires the candidate's pinned dependencies. Staging compiles Python sources without executing them. Release acceptance tests are a separate release engineering requirement.

A plugin is a declarative JSON manifest with `id`, `name`, `version`, `channel`, `runtime_api`, `capability`, `operation` and `tests`. Runtime API is currently 1. Text transform plugins can use `upper`, `lower` or `trim`. Text statistics plugins can use `count`. Each test supplies `input` and `expected`. Fixture validation and execution run a fixed worker in a clean temporary directory. The runtime never imports plugin-authored code or grants filesystem and network permissions to these operations. An update cannot change a plugin's established capability.

The selected release starts as a separate process from a versioned directory. Keep the base launcher and runtime intact, and save an offline database backup before selecting a new application version. Rollback changes the chosen application directory. If a version migrated its data, use the documented backup restore procedure before starting the older release. To recover when there is no prior staged release, run the original base launcher with the compatible backup.

Model verification checks a locally supplied GGUF and its trusted digest. The owner selects models by editing the local model manifest, and the existing inference resource gates remain in effect. There is no automatic code activation or weight download.
