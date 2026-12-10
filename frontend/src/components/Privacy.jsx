import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

let cached = null;
/** Institute name, privacy contact and the AI services in use, from the server (fetched once). */
export function usePublicConfig() {
  const [cfg, setCfg] = useState(cached);
  useEffect(() => {
    if (cached) return;
    api.get("/auth/public-config").then((c) => { cached = c; setCfg(c); }).catch(() => {});
  }, []);
  return cfg;
}

const aiWho = (cfg) => [...(cfg?.ai_external ?? []), ...(cfg?.ai_local ? ["a model hosted by the institute"] : [])].join(" and ");

/** One line under every AI feature: it is AI, it can be wrong, and where the text goes. */
export function AiNote({ className = "" }) {
  const cfg = usePublicConfig();
  if (!cfg?.ai_used) return null;
  const ext = cfg.ai_external?.length;
  return (
    <p className={`ai-note ${className}`}>
      AI-generated, may contain mistakes. {ext ? `Your text may be processed by an external AI service (${cfg.ai_external.join(", ")}). ` : "Processed by a model hosted by your institute. "}
      <Link to="/privacy" target="_blank">Privacy notice</Link>
    </p>
  );
}

export function PrivacyNotice() {
  const cfg = usePublicConfig();
  const who = cfg?.institute ?? "Your institute";
  const ai = cfg ? aiWho(cfg) : "";
  return (
    <article className="privacy">
      <h1>Privacy notice</h1>
      <p className="muted">{who} · version {cfg?.privacy_version ?? ""}</p>

      <h2>Who is responsible</h2>
      <p>{who} is responsible for the personal data in this platform. For questions or requests about your data, contact {cfg?.privacy_contact || "your program office"}.</p>

      <h2>What we collect</h2>
      <ul>
        <li>Your name, e-mail address, student ID, course and cohort.</li>
        <li>Your learning records: attendance, assessment and project scores, mock interviews, weekly activity and skills.</li>
        <li>Notes, feedback and follow-ups written by your mentor.</li>
        <li>What you type into the AI Assistant, and the resume or job text you paste into Job Match.</li>
      </ul>

      <h2>Why we use it</h2>
      <p>To follow your progress, support you through your course, prepare you for placement, and give you personal suggestions. We do not use it for anything else.</p>

      <h2>Who can see it</h2>
      <p>You see your own data. Your mentor sees the data of the students they follow. Program administrators see all students so they can run the program. Nobody else has access.</p>

      <h2>Outside services</h2>
      <ul>
        <li>E-mail: activation links and notices are sent through the institute's mail service.</li>
        {cfg?.ai_used
          ? <li>AI features: suggestions, chat answers and resume feedback are produced with {ai}. {cfg.ai_external?.length ? "The text needed to answer you (your progress facts, your question, or your resume and job text) is sent to that service. Please do not paste anything you do not want processed there, such as ID numbers or passwords." : "Nothing leaves the institute's own systems."}</li>
          : <li>AI features: suggestions are produced by rules inside this platform. No external AI service is used.</li>}
      </ul>

      <h2>How long we keep it</h2>
      <p>For as long as you are enrolled and as needed for your training and placement support, or as the law requires. After that it is deleted or archived.</p>

      <h2>Your rights</h2>
      <p>You may ask to see your data, to have it corrected, or to have it erased, and you may withdraw your consent. Write to {cfg?.privacy_contact || "your program office"}. If you are not satisfied with the answer, you can complain to the Data Protection Board of India.</p>

      <p><Link to="/login">Back to sign in</Link></p>
    </article>
  );
}

export default function PrivacyPage() {
  return <div className="privacy-page"><PrivacyNotice /></div>;
}
