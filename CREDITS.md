# Credits and dependency licenses

All cynthia/ and scripts/ project implementation code is original, designed from PLAN.md. Foul Play is an external opponent only; no Foul Play source is read or imported.

Direct components (the setup steps write exact installed versions and a license inventory to `runs/setup/` on your machine; `runs/` is not committed):

| Component | License | Purpose |
| --- | --- | --- |
| poke-engine | MIT | Battle mechanics and MCTS; installed package only |
| Pokémon Showdown | MIT | Local simulator, random teams, replay reconstruction |
| websockets | BSD-3-Clause | Showdown websocket client |
| NumPy | BSD-3-Clause | Numeric features and datasets |
| PyTorch | BSD-3-Clause | Policy and value models |
| pytest | MIT | Tests |

Transitive dependencies and exact installed license metadata are recorded locally under `runs/setup/` when you run the setup steps.

Installed baseline: poke-engine 0.0.48 (MIT, https://github.com/pmariglia/poke-engine), Pokémon Showdown (MIT, https://github.com/smogon/pokemon-showdown), websockets 17.4 (BSD-3-Clause), NumPy 2.5.5 (BSD-3-Clause distribution with bundled notices), pytest 9.2.0 (MIT). After setup, `runs/versions.json` (simulator commit) and `runs/setup/*-licenses.json` (exact inventory) are generated locally.

Python tooling/transitives: pip (MIT), Pygments (BSD-2-Clause), iniconfig (MIT), packaging (Apache-2.0 OR BSD-2-Clause), pluggy (MIT).

Simulator production dependencies: esbuild, aws-ssl-profiles, generate-function, http-parser-js, is-property, lru.min, mysql2, named-placeholders, preact, preact-render-to-string, safe-buffer, safer-buffer, seq-queue, sockjs, sqlstring, ts-chacha20 (all MIT); denque, faye-websocket, long, websocket-driver, websocket-extensions (Apache-2.0). `seq-queue` omits package license metadata; its LICENSE file was checked and is MIT. Optional and development dependencies were omitted.

Python 3.12, Node.js, git, and the Rust compiler are setup tools; no original Rust code is authored. Rust is used only by pip to compile poke-engine. HTTP uses Python's standard-library urllib. PyTorch was installed and all planned finite training runs completed, with no learned checkpoint passing gameplay promotion.

Learning dependencies installed: PyTorch 2.15.0 (BSD-3-Clause), SymPy (BSD-3-Clause), mpmath (BSD-3-Clause), NetworkX (BSD-3-Clause), Jinja2 (BSD-3-Clause), MarkupSafe (BSD-3-Clause), fsspec (BSD-3-Clause), filelock 4.3.3 (MIT), setuptools (MIT). The current filelock release's MIT license was verified at https://pypi.org/project/filelock/ before installation. The initial complete installation passed pip check, but typing_extensions 4.16.0 was then identified as PSF-2.0 and removed to honor the extra-dependency restriction. At that stage, PyTorch learning runs were blocked pending explicit permission; the subsequent user authorization and completed training are recorded below.

Authorized exception (2026-12-06): typing_extensions 4.16.0, PSF-2.0, https://pypi.org/project/typing-extensions/ . The user explicitly approved this one required PyTorch dependency after its purpose and independence from Foul Play were explained. Reinstalled; learning execution may resume. Earlier removal/blocker notes are retained as audit history.

Mechanics diagnostic also tested MIT poke-engine 0.0.47 in the isolated generated directory runs/engine/versions/v047. It failed the same parity gate and did not replace active 0.0.48.

The V2 feature catalog data/dex_features_v2.json is exported by original scripts/export_features_v2.cjs from the credited MIT Pokémon Showdown Dex. It adds public move flags and species metadata; no additional package or Foul Play code is used.

Isolated upstream MIT poke-engine diagnostic: commit f7b147f13637ceecc1b0d1e9172ec232af4d45d0 from https://github.com/pmariglia/poke-engine, compiled only by pip. It matched 4706/10000 damage positions (47.06%), below the unchanged gate; active release remains 0.0.48. Build manifests confirm terastallization enables gen9. data/dex_engine.json is public metadata exported from the credited MIT Showdown Dex.

Isolated experimental native mechanics build: unchanged MIT `owlsowo/poke-engine` commit a3441bc080cf734a33b64986fed3f41e92d72037, upstream pull request https://github.com/pmariglia/poke-engine/pull/29 . License verified at the exact commit and saved with source/binary provenance under runs/engine/versions/struggle_pr29/. pip alone compiles this third-party engine with Gen 9/Tera features; no original Rust is authored. Maturin (MIT OR Apache-2.0) is the Python build backend. The active venv engine and unmodified Foul Play environment remain unchanged; candidate binaries are compared through symmetric isolated workers before adoption.

- Public identity-support data: data/illusion_legal_moves_gen9.json is generated from the credited MIT Pokémon Showdown Dex full learnsets (including inherited/historical/event moves); simulator commit and source hashes are embedded. No additional dependency.

Additional isolated native-source candidates (not active): unchanged MIT Lompta/poke-engine overlay commit 7d50fa5d99cc88d45207c4e1910523e81153b4d0 (existing upstream PR41/43 rampage and Truant/recharge work) and perf commit 2034da4e5e37a3337732f98fee690c411ae826eb (single-thread MCTS storage optimization). Exact-commit MIT LICENSE text verified before compilation; source/archive/license/binary provenance goes under runs/engine/versions/. Compiled only through pip with Gen9/Tera features; no original Rust is authored and native sources are not merged/edited. Active venv/opponent environments stay unchanged. Sources: https://github.com/Lompta/poke-engine/tree/7d50fa5d99cc88d45207c4e1910523e81153b4d0 and https://github.com/Lompta/poke-engine/tree/2034da4e5e37a3337732f98fee690c411ae826eb .

- Unpromoted candidate build: https://github.com/FelixAllistar/poke-engine.git at 90f4d1a3e3d062a1e4d47697fb0840a45d75838a (MIT; isolated runs/engine/versions/native_felix_gen9_v90; no Rust authored, edited or merged).

- Unpromoted candidate build: https://github.com/Hugh-ONeill/poke-engine.git at c67b6de65a75da8bb26b212bb0763a3f32c6728b (MIT; isolated runs/engine/versions/native_hugh_silent_v90; no Rust authored, edited or merged).

- Optional engine patches (December 2026): `engine/patches/` holds four patch files that modify the MIT-licensed poke-engine (`owlsowo/poke-engine` commit a3441bc, itself derived from https://github.com/pmariglia/poke-engine). They are derivative works of poke-engine and stay under its MIT license; the original copyright notice applies. This replaces the earlier statement that no Rust is authored: the patches contain Rust changes, but they are not used by the live bot. See `engine/README.md`.
