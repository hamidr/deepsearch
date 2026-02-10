{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-parts.url = "github:hercules-ci/flake-parts";
  };

  outputs = inputs:
    inputs.flake-parts.lib.mkFlake { inherit inputs; } ({ self, ... }: {
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];

      flake.overlays.default = final: _prev: {
        forage = self.packages.${final.system}.default;
      };

      perSystem = { pkgs, system, lib, ... }:
        let
          python = pkgs.python3;
          py = python.pkgs;

          # ── primp (pre-built wheel) ──────────────────────────────────
          primpVersion = "0.15.0";

          primpSrc = pkgs.fetchurl (
            {
              x86_64-linux = {
                url = "https://files.pythonhosted.org/packages/c3/7b/cbd5d999a07ff2a21465975d4eb477ae6f69765e8fe8c9087dab250180d8/primp-0.15.0-cp38-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl";
                hash = "sha256-wYtFwj+UAWIVYtIzNFUiJCNhequnFoccXo/sTfoOsWE=";
              };
              aarch64-linux = {
                url = "https://files.pythonhosted.org/packages/1b/6e/a6221c612e61303aec2bcac3f0a02e8b67aee8c0db7bdc174aeb8010f975/primp-0.15.0-cp38-abi3-manylinux_2_34_aarch64.whl";
                hash = "sha256-6YWpyyLjP5ajIycuVECqnszKMTjnS4iHeOkmtSRN8IA=";
              };
              x86_64-darwin = {
                url = "https://files.pythonhosted.org/packages/f5/5a/146ac964b99ea7657ad67eb66f770be6577dfe9200cb28f9a95baffd6c3f/primp-0.15.0-cp38-abi3-macosx_10_12_x86_64.whl";
                hash = "sha256-GygfTKQaDGYS1MbmizByrPeG0vfQoiJ82US7qNetZB8=";
              };
              aarch64-darwin = {
                url = "https://files.pythonhosted.org/packages/bc/8a/cc2321e32db3ce64d6e32950d5bcbea01861db97bfb20b5394affc45b387/primp-0.15.0-cp38-abi3-macosx_11_0_arm64.whl";
                hash = "sha256-SJy6tVzXk864+Qu3Qjxupk67UyCP/PegRBOOPGbXcpk=";
              };
            }
            .${system}
          );

          primp = py.buildPythonPackage {
            pname = "primp";
            version = primpVersion;
            format = "wheel";
            src = primpSrc;

            nativeBuildInputs = lib.optionals pkgs.stdenv.hostPlatform.isLinux [
              pkgs.autoPatchelfHook
            ];

            buildInputs = lib.optionals pkgs.stdenv.hostPlatform.isLinux [
              pkgs.stdenv.cc.cc.lib
            ];

            pythonImportsCheck = [ "primp" ];
          };

          # ── ddgs (formerly ddgs) ─────────────────────────
          ddgs = py.buildPythonPackage {
            pname = "ddgs";
            version = "9.10.0";
            format = "wheel";

            src = pkgs.fetchurl {
              url = "https://files.pythonhosted.org/packages/b5/0e/d4b7d6a8df5074cf67bc14adead39955b0bf847c947ff6cad0bb527887f4/ddgs-9.10.0-py3-none-any.whl";
              hash = "sha256-gSM9eTCYNusD598qDSaXrcg8R8NCcTEywLphjx8sbu4=";
            };

            dependencies = [
              py.click
              primp
              py.lxml
              py.httpx
              py.h2
              py.socksio
              py.brotli
              py.fake-useragent
            ];

            # tests require network access
            doCheck = false;

            pythonImportsCheck = [ "ddgs" ];
          };

          # ── forage ────────────────────────────────────────────────────
          forage = py.buildPythonApplication {
            pname = "forage";
            version = "0.1.0";
            pyproject = true;

            src = lib.fileset.toSource {
              root = ./.;
              fileset = lib.fileset.unions [
                ./forage.py
                ./pyproject.toml
              ];
            };

            build-system = [ py.setuptools ];

            dependencies = [
              ddgs
              py.ollama
              py.httpx
              py.beautifulsoup4
            ];

            doCheck = false;

            meta = {
              description = "Local deep research agent using DuckDuckGo + Ollama";
              mainProgram = "forage";
            };
          };
        in
        {
          packages = {
            inherit forage;
            default = forage;
          };

          devShells.default = pkgs.mkShell {
            packages = [
              (python.withPackages (_: [
                ddgs
                py.ollama
                py.httpx
                py.beautifulsoup4
              ]))
            ];
          };
        };
    });
}
