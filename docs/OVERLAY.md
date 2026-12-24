# Personal settings and publishing

One installation can keep its own settings, notes and data in a folder next to the shared code. The shared code
contains no site names; without the folder every setting is neutral and all functions are available.

## Where it is

1. `$VCO_ISF_PRIVATE_ROOT` (an empty value turns the folder off, a missing folder is an error), else
2. `private/` in a source checkout, when that folder exists. An installed wheel only uses the variable.

| Overlay path | Used for |
|---|---|
| `config/site.json` | Settings read by the program, see below |
| `publish.json` | `exclude`: further paths that are never published |
| `docs/`, `tests/` | Local notes, measured results and tests; not read by the program |

## config/site.json

```json
{
  "schema": "vco.isf-site.v1",
  "command_templates": {
    "default": "/path/to/resource-wrapper {resource} -- {command}",
    "optimizer": "/path/to/resource-wrapper {resource} --wait 600 -- {command}"
  }
}
```

| Key | Meaning |
|---|---|
| `command_templates.default` | Wrapper of the ISF stage, the session guardian and, without its own entry, the optimizer |
| `command_templates.optimizer` | Wrapper of optimizer acquisitions (`isf_tool.optim`, resource `sim:slots`) |

The template syntax is described under [Resource wrappers](API.md#resource-wrappers). `VCO_ISF_COMMAND_TEMPLATE`
replaces both templates when it is set, also with an empty value. Keys that start with `_` are comments. A damaged
file or an unknown key stops the launch, so that a typing error cannot start work without its wrapper.

## Publishing

`tools/publish_public.py` exports the committed tree byte for byte without `private/` and the `exclude` paths. It can
run a release scan, compare the export with another checkout and commit it there. It never pushes.

```sh
python3.11 tools/publish_public.py --out NEW_DIR --scan RELEASE_SCAN.py --compare PUBLIC_CHECKOUT
```

`tests/test_publish_public.py` checks that nothing else differs between the export and the repository.
