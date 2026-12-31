// Aus dem Festland wachsen die Berge Schicht für Schicht, sobald die Landschaft zu sehen ist.
if (!matchMedia("(prefers-reduced-motion:reduce)").matches && "IntersectionObserver" in window) {
  const go = s => {
    if (!s.classList.replace("rise-wait", "rise")) return;
    // danach weg damit, sonst beginnt sie beim Drehen des Geräts von vorn
    setTimeout(() => s.classList.remove("rise"), s.querySelectorAll(".s path").length * 32 + 500);
  };
  const eye = new IntersectionObserver(list => list.forEach(e => {
    if (e.isIntersecting) { go(e.target); eye.unobserve(e.target); }
  }), { threshold: .25 });
  const all = document.querySelectorAll(".land-n, .land-w");
  all.forEach(s => { s.classList.add("rise-wait"); eye.observe(s); });
  setTimeout(() => all.forEach(go), 4000);
}
