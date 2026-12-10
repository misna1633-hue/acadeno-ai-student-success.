import { titleCase } from "./format";

/** Normalises the two kinds of student record (full record / common schema) into the same few numbers. */
export function measures(p) {
  if (p.profile_type === "common_schema") {
    const k = p.known ?? {};
    const assign = k.assignments_completed != null && k.assignments_total ? Math.min(100, (k.assignments_completed / k.assignments_total) * 100) : null;
    return { attendance: k.attendance_pct ?? null, assessments: k.average_marks ?? null, third: ["Assignments", assign], overall: p.readiness?.overall ?? null,
             band: p.readiness?.band, next: (p.focus_areas ?? [])[0] ?? null, focus: p.focus_areas ?? [], role: null, topics: null };
  }
  const s = p.student ?? {};
  const plan = p.learning_plan ?? [];
  return { attendance: s.attendance_pct ?? null, assessments: s.avg_assessment_score ?? null, third: ["Projects", s.project_quality_score ?? null], overall: p.readiness?.score ?? null,
           band: p.readiness?.band, next: plan[0]?.label ?? null, focus: plan.map((x) => x.label), role: p.target_role, topics: plan[0]?.topics };
}

export function status(overall) {
  if (overall == null) return { cls: "none", title: "Getting Started", icon: "Sparkles" };
  if (overall >= 70) return { cls: "good", title: "On Track", icon: "CircleCheck" };
  if (overall >= 50) return { cls: "mid", title: "Making Progress", icon: "TrendingUp" };
  return { cls: "low", title: "Needs Support", icon: "LifeBuoy" };
}

/** Skills for the Skill Gap view: [{label, score, target}] with the weakest first. Unknown scores stay null. */
export function skillItems(p) {
  let items;
  if (p.profile_type === "common_schema") items = (p.skills ?? []).map((g) => ({ label: titleCase(g.skill), score: g.score ?? null, target: 70 }));
  else items = (p.skill_gap?.items ?? []).map((g) => ({ label: g.label ?? titleCase(g.skill), score: g.score ?? null, target: g.required ?? 70 }));
  const ratio = (i) => (i.score == null ? 2 : i.score / i.target);
  return items.sort((a, b) => ratio(a) - ratio(b));
}
