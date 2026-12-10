export default function Placeholder({ title }) {
  return (
    <div>
      <h1 style={{ fontSize: 32, marginBottom: 8 }}>{title}</h1>
      <p style={{ color: "var(--muted)" }}>This page is coming soon.</p>
    </div>
  );
}