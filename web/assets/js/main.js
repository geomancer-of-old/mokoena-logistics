// Mokoena Logistics — site scripts
// Static front end: tracking uses sample data and forms do not submit anywhere yet.
(function () {
  'use strict';

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const $ = (id) => document.getElementById(id);

  // ---------- Shared: footer year, active nav link ----------
  const yr = $('yr');
  if (yr) yr.textContent = new Date().getFullYear();

  const page = document.body.dataset.page;
  document.querySelectorAll('.nav-mk .nav-link').forEach((a) => {
    if (a.dataset.page === page) {
      a.classList.add('active');
      a.setAttribute('aria-current', 'page');
    }
  });

  // ---------- Services ----------
  const services = [
    ['bi-envelope-paper', 'Documents', 'Same-day envelopes for contracts, tenders and legal papers across Johannesburg and Pretoria.', 'From R85'],
    ['bi-box-seam', 'Parcels', 'Next-day delivery for boxes up to 30 kg, with SMS updates and proof of delivery.', 'From R95'],
    ['bi-truck', 'Pallet freight', 'Pallets and bulk loads on our 4-ton and 8-ton trucks, with tail-lift on request.', 'Quoted per load'],
    ['bi-building', 'Warehousing', 'Short-term storage, pick-and-pack and returns handling at our Germiston warehouse.', 'Monthly rate'],
  ];
  const svcGrid = $('svcGrid');
  if (svcGrid) {
    svcGrid.innerHTML = services.map(([ic, t, d, p]) => `
      <div class="col-sm-6 col-lg-3"><div class="svc-card p-4 d-flex flex-column">
        <div class="svc-ic mb-3"><i class="bi ${ic}"></i></div>
        <h3 class="fs-5 mb-2">${t}</h3><p class="mb-3">${d}</p>
        <div class="price mt-auto">${p}</div></div></div>`).join('');
  }

  // ---------- Delivery time bars ----------
  const bars = $('bars');
  if (bars) {
    const areas = [['Germiston & East Rand', 6], ['Johannesburg', 8], ['Sandton & Midrand', 10], ['Pretoria', 20], ['West Rand', 22]];
    const max = 24;
    bars.innerHTML = areas.map(([a, h]) => `
      <div class="bar-row"><span>${a}</span><div class="bar"><i style="width:${(h / max) * 100}%"></i></div><b>${h} h</b></div>`).join('');
  }

  // ---------- Tracking (GET /api/track?code=) ----------
  const trackForm = $('trackForm');
  const out = $('trackResult');
  const input = $('trk');

  const showError = (title, detail) => {
    out.innerHTML = `<div class="d-flex gap-3"><i class="bi bi-exclamation-circle fs-2" style="color:#B5562B"></i>
      <div><div class="fw-semibold">${esc(title)}</div><div class="small text-secondary">${esc(detail)}</div></div></div>`;
  };

  async function track(raw) {
    const code = raw.trim().toUpperCase();
    if (!code) { showError('Please enter a tracking number.', 'It starts with MKL-, for example MKL-240117.'); return; }
    out.innerHTML = '<div class="text-secondary">Looking up ' + esc(code) + '…</div>';
    let res, p;
    try {
      res = await fetch('/api/track?code=' + encodeURIComponent(code), { headers: { Accept: 'application/json' } });
      p = await res.json();
    } catch (_) {
      showError('Tracking is unavailable right now.', 'Please try again in a few minutes, or call 011 000 4120.');
      return;
    }
    if (res.status === 404) { showError(`We couldn't find ${code}`, 'Check the number on your SMS or waybill, or call 011 000 4120.'); return; }
    if (!res.ok) { showError('That tracking number doesn\'t look right.', p.error || 'Tracking numbers look like MKL-123456.'); return; }

    const delivered = p.status === 'delivered';
    out.innerHTML = `
      <div class="d-flex flex-wrap justify-content-between gap-2 mb-3">
        <div><div class="small text-secondary">${esc(p.code)} · ${esc(p.service)}</div>
          <div class="fs-4 fw-semibold" style="font-family:Outfit;color:#0E4D52">To ${esc(p.to)}</div></div>
        <div class="text-sm-end"><div class="small text-secondary">${delivered ? 'Status' : 'Expected'}</div>
          <div class="fw-semibold">${esc(delivered ? 'Delivered' : (p.eta || 'To be confirmed'))}</div></div>
      </div>
      <ol class="steps">${p.events.map((e, i) => {
        const last = i === p.events.length - 1;
        return `<li class="${last && !delivered ? 'now' : 'done'}"><div class="t">${esc(e.status)}</div>
          <div class="m">${esc(e.location)} · ${esc(e.time)}</div></li>`;
      }).join('')}</ol>`;
  }

  if (trackForm && out && input) {
    trackForm.addEventListener('submit', (e) => { e.preventDefault(); track(input.value); });
    document.querySelectorAll('[data-code]').forEach((b) =>
      b.addEventListener('click', () => { input.value = b.dataset.code; track(b.dataset.code); }));
    // Support track.html?code=MKL-240117 (from the home page quick-track box)
    let code = '';
    try { code = new URLSearchParams(location.search).get('code') || ''; } catch (_) { /* ignore */ }
    if (code) { input.value = code; track(code); }
  }

  // ---------- Contact form (POST /api/contact) ----------
  const contactForm = $('contactForm');
  if (contactForm) {
    contactForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const sent = $('sent');
      if (!contactForm.checkValidity()) { contactForm.classList.add('was-validated'); return; }
      const body = {
        name: $('cName').value, phone: $('cPhone').value, email: $('cEmail').value,
        type: $('cType').value, message: $('cMsg').value, consent: $('cPopia').checked,
      };
      const btn = contactForm.querySelector('button[type=submit]');
      btn.disabled = true;
      sent.style.display = 'block';
      try {
        const res = await fetch('/api/contact', {
          method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify(body),
        });
        if (res.status === 201) {
          sent.textContent = `Thanks, ${body.name.trim()}. We've received your message and will reply within one working day.`;
          contactForm.reset();
          contactForm.classList.remove('was-validated');
        } else if (res.status === 422) {
          const { errors } = await res.json();
          sent.textContent = Object.values(errors).join(' ');
        } else {
          sent.textContent = 'Something went wrong sending your message. Please try again, or call 011 000 4120.';
        }
      } catch (_) {
        sent.textContent = 'We couldn\'t reach our server. Please try again, or call 011 000 4120.';
      } finally {
        btn.disabled = false;
      }
    });
  }

})();
