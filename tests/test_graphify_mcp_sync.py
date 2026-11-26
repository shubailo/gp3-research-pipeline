import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import graphify_manager


class TestGraphifyMcpSync(unittest.TestCase):
    def _build_fake_workspace(self, tmp: Path) -> tuple[Path, Path, list[Path]]:
        root = tmp / "repo"
        projects = root / "projects"
        (root / "graphify-out").mkdir(parents=True)
        (root / "graphify-out" / "graph.json").write_text('{"nodes":[{"id":"fixture","source_file":"project.md"}],"links":[]}', encoding="utf-8")

        for slug in ("proj_a", "proj_b", "proj_c"):
            gdir = projects / slug / "graphify-out"
            gdir.mkdir(parents=True)
            (gdir / "graph.json").write_text('{"nodes":[{"id":"fixture","source_file":"project.md"}],"links":[]}', encoding="utf-8")

        mcp_target = tmp / "mcp_config.json"
        mcp_target.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "context7": {"command": "npx", "args": []},
                        "graphify-stale": {"command": "old", "args": []},
                    }
                }
            ),
            encoding="utf-8",
        )
        return root, projects, [mcp_target]

    def test_selective_sync_registers_only_system_and_active_projects(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            root, projects, targets = self._build_fake_workspace(tmp)
            active_cfg = root / ".agent" / "graphify_mcp_active.json"
            active_cfg.parent.mkdir(parents=True)
            active_cfg.write_text(
                json.dumps({"active_projects": ["proj_a"]}), encoding="utf-8"
            )

            with (
                patch.object(graphify_manager, "ROOT_DIR", root),
                patch.object(graphify_manager, "PROJECTS_DIR", projects),
                patch.object(graphify_manager, "ACTIVE_MCP_CONFIG", active_cfg),
                patch.object(graphify_manager, "find_graphify_bin", return_value="graphify-mcp"),
            ):
                rc = graphify_manager.sync_mcp_configs(mcp_targets=targets)

            self.assertEqual(rc, 0)
            servers = json.loads(targets[0].read_text(encoding="utf-8"))["mcpServers"]
            self.assertIn("context7", servers)
            self.assertIn("graphify-gp3-system", servers)
            self.assertIn("graphify-proj-a", servers)
            self.assertNotIn("graphify-stale", servers)
            self.assertNotIn("graphify-proj-b", servers)
            self.assertNotIn("graphify-proj-c", servers)

    def test_all_projects_flag_registers_every_built_graph(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            root, projects, targets = self._build_fake_workspace(tmp)
            active_cfg = root / ".agent" / "graphify_mcp_active.json"
            active_cfg.parent.mkdir(parents=True)
            active_cfg.write_text(
                json.dumps({"active_projects": ["proj_a"]}), encoding="utf-8"
            )

            with (
                patch.object(graphify_manager, "ROOT_DIR", root),
                patch.object(graphify_manager, "PROJECTS_DIR", projects),
                patch.object(graphify_manager, "ACTIVE_MCP_CONFIG", active_cfg),
                patch.object(graphify_manager, "find_graphify_bin", return_value="graphify-mcp"),
            ):
                rc = graphify_manager.sync_mcp_configs(all_projects=True, mcp_targets=targets)

            self.assertEqual(rc, 0)
            servers = json.loads(targets[0].read_text(encoding="utf-8"))["mcpServers"]
            for key in (
                "graphify-gp3-system",
                "graphify-proj-a",
                "graphify-proj-b",
                "graphify-proj-c",
            ):
                self.assertIn(key, servers)

    def test_missing_active_config_falls_back_to_all(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            root, projects, targets = self._build_fake_workspace(tmp)
            missing_cfg = root / ".agent" / "missing.json"

            with (
                patch.object(graphify_manager, "ROOT_DIR", root),
                patch.object(graphify_manager, "PROJECTS_DIR", projects),
                patch.object(graphify_manager, "ACTIVE_MCP_CONFIG", missing_cfg),
                patch.object(graphify_manager, "find_graphify_bin", return_value="graphify-mcp"),
            ):
                rc = graphify_manager.sync_mcp_configs(mcp_targets=targets)

            self.assertEqual(rc, 0)
            servers = json.loads(targets[0].read_text(encoding="utf-8"))["mcpServers"]
            self.assertEqual(len(servers), 5)  # context7 + system + 3 projects


if __name__ == "__main__":
    unittest.main()
