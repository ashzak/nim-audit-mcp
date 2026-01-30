"""Kubernetes cluster scanning tool."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class ClusterTool(Tool):
    """Scan Kubernetes cluster for NIM GPU compatibility."""

    @property
    def name(self) -> str:
        return "cluster_scan"

    @property
    def description(self) -> str:
        return "Scan a Kubernetes cluster to check GPU compatibility across all nodes"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="image",
                type="string",
                description="NIM image reference",
            ),
            ToolParameter(
                name="kubeconfig",
                type="string",
                description="Path to kubeconfig file",
                required=False,
                default=None,
            ),
            ToolParameter(
                name="context",
                type="string",
                description="Kubernetes context to use",
                required=False,
                default=None,
            ),
            ToolParameter(
                name="namespace",
                type="string",
                description="Kubernetes namespace to check",
                required=False,
                default=None,
            ),
        ]

    def execute(
        self,
        image: str,
        kubeconfig: str | None = None,
        context: str | None = None,
        namespace: str | None = None,
        **kwargs: Any,
    ) -> list[Fact]:
        """Execute cluster scan and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import NIMImage, CompatChecker

            # Load image
            try:
                nim_image = NIMImage.from_local(image)
            except Exception:
                nim_image = NIMImage.from_registry(image)

            # Get cluster nodes
            nodes = self._get_cluster_nodes(kubeconfig, context, namespace)

            if not nodes:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="No GPU nodes found",
                    detail="No GPU nodes found in the Kubernetes cluster",
                    severity=FactSeverity.HIGH,
                ))
                return facts

            # Check compatibility for each node
            checker = CompatChecker()
            compatible_count = 0
            total_gpus = 0

            for node in nodes:
                result = checker.check(
                    nim_image,
                    gpu=node.get("gpu"),
                    driver_version=node.get("driver_version"),
                )

                node_compatible = result.report.compatible if result.report else False
                gpu_count = node.get("gpu_count", 0)
                total_gpus += gpu_count

                if node_compatible:
                    compatible_count += 1
                    facts.append(Fact(
                        id=str(uuid.uuid4()),
                        category=FactCategory.COMPATIBILITY,
                        source=self.name,
                        title=f"Node {node['name']} compatible",
                        detail=f"{gpu_count}x {node.get('gpu', 'Unknown')} GPUs",
                        severity=FactSeverity.INFO,
                        data={
                            "node": node["name"],
                            "gpu": node.get("gpu"),
                            "gpu_count": gpu_count,
                            "compatible": True,
                        },
                    ))
                else:
                    issues = result.report.compatibility_issues if result.report else []
                    facts.append(Fact(
                        id=str(uuid.uuid4()),
                        category=FactCategory.COMPATIBILITY,
                        source=self.name,
                        title=f"Node {node['name']} NOT compatible",
                        detail=f"{gpu_count}x {node.get('gpu', 'Unknown')} - {', '.join(issues) or 'Unknown issue'}",
                        severity=FactSeverity.HIGH,
                        data={
                            "node": node["name"],
                            "gpu": node.get("gpu"),
                            "gpu_count": gpu_count,
                            "compatible": False,
                            "issues": issues,
                        },
                    ))

            # Summary fact
            all_compatible = compatible_count == len(nodes)
            facts.insert(0, Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.COMPATIBILITY,
                source=self.name,
                title="Cluster compatibility summary",
                detail=f"{compatible_count}/{len(nodes)} nodes compatible, {total_gpus} total GPUs",
                severity=FactSeverity.INFO if all_compatible else FactSeverity.HIGH,
                data={
                    "compatible_nodes": compatible_count,
                    "total_nodes": len(nodes),
                    "total_gpus": total_gpus,
                    "all_compatible": all_compatible,
                },
            ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.COMPATIBILITY,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use cluster scanning",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.COMPATIBILITY,
                source=self.name,
                title="Cluster scan error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts

    def _get_cluster_nodes(
        self,
        kubeconfig: str | None,
        context: str | None,
        namespace: str | None,
    ) -> list[dict]:
        """Get GPU nodes from Kubernetes cluster."""
        import subprocess
        import json

        cmd = ["kubectl", "get", "nodes", "-o", "json"]
        if kubeconfig:
            cmd.extend(["--kubeconfig", kubeconfig])
        if context:
            cmd.extend(["--context", context])

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                return []

            data = json.loads(result.stdout)
            nodes = []

            for item in data.get("items", []):
                metadata = item.get("metadata", {})
                labels = metadata.get("labels", {})
                status = item.get("status", {})
                capacity = status.get("capacity", {})

                # Check for GPU resources
                gpu_count = 0
                if "nvidia.com/gpu" in capacity:
                    try:
                        gpu_count = int(capacity["nvidia.com/gpu"])
                    except (ValueError, TypeError):
                        pass

                if gpu_count > 0:
                    gpu_name = labels.get(
                        "nvidia.com/gpu.product",
                        labels.get("accelerator", "Unknown"),
                    )
                    driver_version = labels.get("nvidia.com/driver.version")

                    nodes.append({
                        "name": metadata.get("name"),
                        "gpu": gpu_name,
                        "gpu_count": gpu_count,
                        "driver_version": driver_version,
                    })

            return nodes

        except FileNotFoundError:
            return []
        except subprocess.TimeoutExpired:
            return []
        except Exception:
            return []
