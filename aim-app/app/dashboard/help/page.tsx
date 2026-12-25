import Link from "next/link";

export default function CoachHelpPage() {
  return (
    <div className="dashboard-page max-w-4xl space-y-6">
      <header>
        <p className="dashboard-eyebrow">Coach pilot</p>
        <h1 className="mt-2 text-3xl font-semibold text-ink">Help with your film workspace</h1>
        <p className="mt-3 text-subtext">Start with the steps below. If you are still blocked, contact the person who invited you to the pilot using your existing private support channel.</p>
      </header>

      <section className="section-card space-y-3" aria-labelledby="upload-help">
        <h2 id="upload-help" className="text-xl font-semibold text-ink">Upload or processing trouble</h2>
        <ul className="list-disc space-y-2 pl-5 text-sm text-subtext">
          <li>Choose the correct team and an authorized MP4 or MOV file up to 5 GB. A roster or box score is not required.</li>
          <li>Keep the upload page open while bytes transfer. Pause/resume works in the same mounted workspace with the same selected file; closing or reloading the page can lose an incomplete upload session.</li>
          <li>After transfer is accepted, processing continues on AIM. Reopen the film library and refresh status before uploading another copy.</li>
          <li>For a failed processing job, open the film and use the available retry or status-recheck action. A video that is ready to play does not mean its stats are complete.</li>
          <li>Link import works only with configured, authorized direct downloads. An ordinary Hudl watch page or sign-in link is not a supported download. Device upload remains available.</li>
        </ul>
        <Link href="/dashboard?tab=film" className="inline-block font-semibold text-accent">Open film library</Link>
      </section>

      <section className="section-card space-y-3" aria-labelledby="stats-help">
        <h2 id="stats-help" className="text-xl font-semibold text-ink">Playback, stats, or team access</h2>
        <ul className="list-disc space-y-2 pl-5 text-sm text-subtext">
          <li>If a video cannot load, check your connection and use the playback retry action to request fresh access. Do not share the video URL.</li>
          <li>Draft counts may be partial or unknown. Missing values are not zero, and jersey metadata does not establish player identity in film.</li>
          <li>Review and correction are optional. You can watch ready film and inspect available breakdowns without completing a review.</li>
          <li>If a request times out, check current status before deliberately retrying. A timeout does not prove the server stopped working.</li>
          <li>Ask your coach or team administrator for an invite if a team is missing. Coaches manage roster changes; other members can view the roster.</li>
        </ul>
        <Link href="/dashboard?tab=teams" className="inline-block font-semibold text-accent">Open team workspace</Link>
      </section>

      <section className="section-card space-y-3" aria-labelledby="report-help">
        <h2 id="report-help" className="text-xl font-semibold text-ink">Report a pilot issue safely</h2>
        <p className="text-sm text-subtext">Tell your pilot organizer which screen and action failed, what you expected, the approximate time and timezone, your browser/device, and whether retrying helped. Use a private game reference they already know.</p>
        <p className="text-sm font-medium text-ink">Never send passwords, verification or invite tokens, signed playback/download URLs, or private student film in a public issue. Remove identifying information before sharing screenshots.</p>
        <p className="text-sm text-subtext">AIM does not submit a support ticket from this page. Your pilot organizer will provide the support contact and handle access, processing, or deployment problems.</p>
      </section>
    </div>
  );
}
