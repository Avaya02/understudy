"use client";

import { useEffect, useRef, useState } from "react";
import { pct } from "@/lib/api";
import { modelName, setName, studentVersion, type ConsoleData, type ModelRow } from "@/lib/console";
import { Status } from "./parts";

const HEIGHT = 300;
const EDGE = { top: 16, right: 8, bottom: 40, left: 48 };
const FLOOR = 0.5; // The axis starts at 50%, and says so.
const TICKS = [0.5, 0.6, 0.7, 0.8, 0.9, 1];
const SERIES = [
  { set: "held-out exam", color: "#f2f0ec", dash: undefined },
  { set: "frozen/exam-v1", color: "#7ca6f5", dash: "6 5" },
];

const y = (share: number) => EDGE.top + ((1 - share) / (1 - FLOOR)) * (HEIGHT - EDGE.top - EDGE.bottom);

// The chart is drawn at its real width, so its text never shrinks on a phone.
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(entry.contentRect.width, 280)));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

export function VersionChart({ data }: { data: ConsoleData }) {
  const [open, setOpen] = useState<number | null>(null);
  const [box, width] = useWidth();
  const students = data.models
    .filter((model) => studentVersion(model.name))
    .sort((a, b) => studentVersion(a.name)! - studentVersion(b.name)!);
  const inner = width - EDGE.left - EDGE.right;
  const slot = inner / students.length;
  const x = (index: number) => EDGE.left + slot * (index + 0.5);
  const series = SERIES.filter((line) => data.set_names.includes(line.set));

  return (
    <figure>
      <ul className="flex flex-wrap gap-x-6 gap-y-2 text-[14px] text-text/70">
        {series.map((line) => (
          <li key={line.set} className="flex items-center gap-2.5">
            <svg width="28" height="8" aria-hidden>
              <line x1="0" x2="28" y1="4" y2="4" stroke={line.color} strokeWidth="2" strokeDasharray={line.dash} />
            </svg>
            {setName(data, line.set)}
          </li>
        ))}
      </ul>
      <div ref={box} className="mt-4">
        <svg width={width} height={HEIGHT} className="block max-w-full" role="img" aria-label="Invoices fully right, by student version. The table below has every number.">
          {TICKS.map((tick) => (
            <g key={tick}>
              <line x1={EDGE.left} x2={width - EDGE.right} y1={y(tick)} y2={y(tick)} stroke="white" strokeOpacity="0.08" />
              <text x={EDGE.left - 12} y={y(tick) + 4} textAnchor="end" fontSize="12" className="fill-text/55 tabular-nums">
                {pct(tick, 0)}
              </text>
            </g>
          ))}
          {open !== null && <line x1={x(open)} x2={x(open)} y1={EDGE.top} y2={HEIGHT - EDGE.bottom} stroke="white" strokeOpacity="0.25" />}
          {series.map((line) => {
            const points = students
              .map((student, index) => ({ index, score: student.scores[line.set] }))
              .filter((point) => point.score);
            return (
              <g key={line.set}>
                <polyline
                  points={points.map((point) => `${x(point.index)},${y(point.score.fully_right)}`).join(" ")}
                  fill="none"
                  stroke={line.color}
                  strokeWidth="2"
                  strokeDasharray={line.dash}
                  strokeLinejoin="round"
                />
                {points.map((point) => (
                  <circle key={point.index} cx={x(point.index)} cy={y(point.score.fully_right)} r="5" fill={line.color} stroke="#111110" strokeWidth="2" />
                ))}
              </g>
            );
          })}
          {students.map((student, index) => (
            <g key={student.name}>
              <text x={x(index)} y={HEIGHT - 16} textAnchor="middle" fontSize="13" className="fill-text/75">
                {modelName(student.name)}
              </text>
              <rect
                x={x(index) - slot / 2}
                y={0}
                width={slot}
                height={HEIGHT}
                fill="transparent"
                onMouseEnter={() => setOpen(index)}
                onMouseLeave={() => setOpen(null)}
              />
            </g>
          ))}
        </svg>
      </div>
      <VersionTable data={data} students={students} open={open} />
    </figure>
  );
}

function VersionTable({ data, students, open }: { data: ConsoleData; students: ModelRow[]; open: number | null }) {
  return (
    <div className="mt-4">
      <table className="w-full text-left text-[15px] tabular-nums">
        <thead className="text-text/60">
          <tr className="border-b border-white/10 align-bottom">
            <th className="py-3 pr-4 font-normal">Version</th>
            {SERIES.map((line) => (
              <th key={line.set} className="py-3 pr-4 text-right font-normal">
                {setName(data, line.set)}
              </th>
            ))}
            <th className="py-3 pl-2 font-normal sm:pl-6">Decision</th>
          </tr>
        </thead>
        <tbody>
          {students.map((student, index) => (
            <tr key={student.name} className={`border-b border-white/10 ${open === index ? "bg-white/[0.04]" : ""}`}>
              <td className="py-3 pr-4">{modelName(student.name)}</td>
              {SERIES.map((line) => (
                <td key={line.set} className="py-3 pr-4 text-right">
                  {pct(student.scores[line.set]?.fully_right)}
                </td>
              ))}
              <td className="py-3 pl-2 sm:pl-6">
                <Decision data={data} student={student} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Decision({ data, student }: { data: ConsoleData; student: ModelRow }) {
  const gate = data.gates.find((verdict) => verdict.candidate === student.name);
  if (!gate) return <Status tone="quiet">First version</Status>;
  if (!gate.passed) return <Status tone="bad">Turned away</Status>;
  return <Status tone="good">{student.is_live ? "Passed, current" : "Passed"}</Status>;
}
