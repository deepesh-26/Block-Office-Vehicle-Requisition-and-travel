function renderNav(active) {
  const items = [
    { href: "index.html", label: "Raise Requisition" },
    { href: "approve.html", label: "Approve Requisitions" },
    { href: "vehicles.html", label: "Vehicle View" },
  ];
  const nav = document.createElement("nav");
  const brand = document.createElement("span");
  brand.className = "brand";
  brand.textContent = "Block Office Vehicle System";
  nav.appendChild(brand);
  items.forEach((it) => {
    const a = document.createElement("a");
    a.href = it.href;
    a.textContent = it.label;
    if (it.href === active) a.className = "active";
    nav.appendChild(a);
  });
  document.body.prepend(nav);
}
