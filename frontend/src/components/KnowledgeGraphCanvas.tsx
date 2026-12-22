"use client";

import "@xyflow/react/dist/style.css";

import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { useMemo } from "react";

import type {
  KnowledgeGraphEdgeView,
  KnowledgeGraphNodeView,
} from "@/types/intelligence";

const NODE_TYPE_ORDER: Record<string, number> = {
  research_session: 0,
  topic: 1,
  source: 2,
  evidence: 3,
  claim: 4,
  contradiction: 5,
  research_gap: 6,
};

const NODE_TYPE_STYLES: Record<string, string> = {
  research_session: "#7c3aed",
  topic: "#0284c7",
  source: "#059669",
  evidence: "#2563eb",
  claim: "#d97706",
  contradiction: "#e11d48",
  research_gap: "#ea580c",
};

interface KnowledgeGraphCanvasProps {
  nodes: KnowledgeGraphNodeView[];
  edges: KnowledgeGraphEdgeView[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  onSelectNode: (node: KnowledgeGraphNodeView) => void;
  onSelectEdge: (edge: KnowledgeGraphEdgeView) => void;
}

export function KnowledgeGraphCanvas({
  nodes,
  edges,
  selectedNodeId,
  selectedEdgeId,
  onSelectNode,
  onSelectEdge,
}: KnowledgeGraphCanvasProps) {
  const flowNodes: Node[] = useMemo(() => {
    const colCounts: Record<number, number> = {};
    return nodes.map((n) => {
      const col = NODE_TYPE_ORDER[n.node_type] ?? 3;
      const row = colCounts[col] ?? 0;
      colCounts[col] = row + 1;
      const accent = NODE_TYPE_STYLES[n.node_type] ?? "#52525b";
      const isSelected = n.id === selectedNodeId;
      return {
        id: n.id,
        position: { x: col * 240, y: row * 110 },
        data: {
          label: `[${n.node_type.toUpperCase()}] ${n.label.slice(0, 48)}`,
        },
        style: {
          background: "#18181b",
          color: "#f4f4f5",
          border: isSelected ? `2px solid #a78bfa` : `1px solid ${accent}`,
          borderRadius: "8px",
          padding: "8px 10px",
          fontSize: "11px",
          width: 210,
        },
      };
    });
  }, [nodes, selectedNodeId]);

  const flowEdges: Edge[] = useMemo(() => {
    return edges.map((e) => {
      const isPending = e.review_status === "pending";
      const isSelected = e.id === selectedEdgeId;
      return {
        id: e.id,
        source: e.source_node_id,
        target: e.target_node_id,
        label: isPending
          ? `${e.relationship_type} (pending)`
          : e.relationship_type,
        animated: isPending,
        markerEnd: { type: MarkerType.ArrowClosed },
        style: {
          stroke: isSelected
            ? "#a78bfa"
            : e.relationship_type === "CONTRADICTS"
              ? "#f43f5e"
              : "#71717a",
          strokeDasharray: isPending ? "5 5" : undefined,
          strokeWidth: isSelected ? 2.5 : 1.5,
        },
        labelStyle: { fill: "#d4d4d8", fontSize: 10 },
        labelBgStyle: { fill: "#09090b", fillOpacity: 0.85 },
      };
    });
  }, [edges, selectedEdgeId]);

  const nodeMap = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const edgeMap = useMemo(() => new Map(edges.map((e) => [e.id, e])), [edges]);

  return (
    <div
      className="h-[460px] w-full rounded-xl border border-zinc-800 bg-zinc-950"
      aria-label="Interactive Knowledge Graph Canvas"
    >
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        fitView
        onNodeClick={(_, node) => {
          const found = nodeMap.get(node.id);
          if (found) onSelectNode(found);
        }}
        onEdgeClick={(_, edge) => {
          const found = edgeMap.get(edge.id);
          if (found) onSelectEdge(found);
        }}
      >
        <Background color="#27272a" gap={18} />
        <Controls />
        <MiniMap
          nodeColor={(n) =>
            (n.style?.border as string | undefined)?.split(" ").pop() || "#52525b"
          }
          maskColor="rgba(9, 9, 11, 0.75)"
        />
      </ReactFlow>
    </div>
  );
}

interface KnowledgeGraphTableFallbackProps {
  nodes: KnowledgeGraphNodeView[];
  edges: KnowledgeGraphEdgeView[];
  onSelectNode: (node: KnowledgeGraphNodeView) => void;
  onSelectEdge: (edge: KnowledgeGraphEdgeView) => void;
}

export function KnowledgeGraphTableFallback({
  nodes,
  edges,
  onSelectNode,
  onSelectEdge,
}: KnowledgeGraphTableFallbackProps) {
  const nodeLabelMap = useMemo(
    () => new Map(nodes.map((n) => [n.id, n.label])),
    [nodes],
  );

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto rounded-xl border border-zinc-800 bg-zinc-950">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-zinc-800 bg-zinc-900/70 text-zinc-400">
            <tr>
              <th className="px-3 py-2">Type</th>
              <th className="px-3 py-2">Label</th>
              <th className="px-3 py-2">Description</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800/70">
            {nodes.map((n) => (
              <tr
                key={n.id}
                onClick={() => onSelectNode(n)}
                className="cursor-pointer hover:bg-zinc-900/60"
              >
                <td className="px-3 py-2 font-medium text-violet-300">
                  {n.node_type}
                </td>
                <td className="px-3 py-2 text-zinc-100">{n.label}</td>
                <td className="px-3 py-2 text-zinc-400">
                  {n.description?.slice(0, 100) || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="overflow-x-auto rounded-xl border border-zinc-800 bg-zinc-950">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-zinc-800 bg-zinc-900/70 text-zinc-400">
            <tr>
              <th className="px-3 py-2">Source</th>
              <th className="px-3 py-2">Relationship</th>
              <th className="px-3 py-2">Target</th>
              <th className="px-3 py-2">Origin / Review</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800/70">
            {edges.map((e) => (
              <tr
                key={e.id}
                onClick={() => onSelectEdge(e)}
                className="cursor-pointer hover:bg-zinc-900/60"
              >
                <td className="px-3 py-2 text-zinc-200">
                  {nodeLabelMap.get(e.source_node_id) || e.source_node_id}
                </td>
                <td className="px-3 py-2 font-medium text-amber-300">
                  {e.relationship_type}
                </td>
                <td className="px-3 py-2 text-zinc-200">
                  {nodeLabelMap.get(e.target_node_id) || e.target_node_id}
                </td>
                <td className="px-3 py-2 text-zinc-400">
                  {e.discovery_method} ({e.review_status})
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
