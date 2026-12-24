(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const rupees = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });

  /* The fare that splits. CSS moves the panels; this sets the count, the sums and the fit. */
  document.querySelectorAll('[data-split]').forEach((split) => {
    const fare = split.querySelector('[data-fare]');
    const radios = [...split.querySelectorAll('input[type="radio"]')];
    const sums = [...split.querySelectorAll('[data-sum]')];
    const result = split.querySelector('[data-result]');
    const words = ['', 'You pay it all', 'Two of you', 'Three of you', 'Four of you'];
    let riders = 4;

    // Largest size at which the figure still fits its seat, measured at the final width of the type.
    const ruler = document.createElement('span');
    ruler.className = 'split__sum';
    ruler.style.cssText = 'position:absolute;visibility:hidden;transition:none;font-size:100px';
    split.append(ruler);

    const draw = () => {
      const total = Math.min(9999, Math.max(1, Math.round(Number(fare.value) || 0)));
      const each = '₹' + rupees.format(Math.round(total / riders));
      split.dataset.n = riders;
      sums.forEach((sum) => { sum.textContent = each; });
      ruler.textContent = each;
      const stacked = matchMedia('(max-width: 46rem)').matches;
      const stage = split.querySelector('.split__stage').getBoundingClientRect();
      const wide = stacked ? stage.width * 0.62 : stage.width / riders - 48;
      const tall = stacked ? (stage.height / riders) * 0.8 : stage.height * 0.72;
      const cap = stacked ? stage.width * 0.3 : stage.width * (riders === 1 ? 0.24 : 0.17);
      split.style.setProperty('--fit', Math.min(cap, tall / 0.74, (wide / ruler.getBoundingClientRect().width) * 100) + 'px');
      result.textContent = riders === 1 ? `${words[1]}, ${each}` : `${words[riders]}, ${each} each`;
    };
    const setRiders = (n) => { riders = n; radios.forEach((r) => { r.checked = Number(r.value) === n; }); draw(); };

    radios.forEach((r) => r.addEventListener('change', () => { touched = true; setRiders(Number(r.value)); }));
    fare.addEventListener('input', () => { touched = true; draw(); });
    addEventListener('resize', draw);

    // One authored moment: the whole fare, then the split.
    let touched = false;
    if (calm) setRiders(4);
    else {
      setRiders(1);
      const begin = () => setTimeout(() => { if (!touched) setRiders(4); }, 900);
      document.fonts.ready.then(() => { draw(); begin(); });
    }
    if (calm) document.fonts.ready.then(draw);
  });

  /* Draggable trips, on smooothy. Without it the list is an ordinary scroller. */
  document.querySelectorAll('[data-rail]').forEach((rail) => {
    const section = rail.closest('section');
    const room = rail.parentElement.clientWidth;
    if (calm || !window.Smooothy || rail.scrollWidth <= room + 24) return;
    rail.classList.add('is-smooth');
    section.classList.add('is-smooth-ready');
    let tilt = 0;
    const slider = new window.Smooothy(rail, {
      infinite: false, snap: true, lerpFactor: 0.14, bounceLimit: 0.4,
      dragSensitivity: 1 / rail.firstElementChild.offsetWidth, // the card stays under the pointer
      setOffset: ({ wrapperWidth }) => wrapperWidth,
      onUpdate: ({ speed }) => {
        tilt += (Math.max(-5, Math.min(5, speed * 9)) - tilt) * 0.12;
        rail.style.setProperty('--tilt', (Math.abs(tilt) < 0.02 ? 0 : tilt.toFixed(2)) + 'deg');
      },
    });
    const [back, next] = section.querySelectorAll('[data-rail-nav]');
    back.addEventListener('click', () => slider.goToPrev());
    next.addEventListener('click', () => slider.goToNext());
    rail.addEventListener('focusin', (e) => {
      if (!e.target.matches(':focus-visible')) return;
      rail.scrollLeft = 0;
      slider.goToIndex([...rail.children].indexOf(e.target.closest('li')));
    });
    // A drag must not open the trip under the pointer, and a short flick still moves one card.
    let startX = 0, startAt = 0, held = false;
    rail.addEventListener('pointerdown', (e) => { startX = e.clientX; startAt = Math.round(slider.target); held = true; }, true);
    const letGo = (x) => {
      if (!held) return;
      held = false;
      const moved = (x - startX) / rail.firstElementChild.offsetWidth;
      if (Math.abs(moved) < 0.12 || Math.abs(moved) >= 0.5) return;
      requestAnimationFrame(() => { slider.target = Math.max(slider.maxScroll, Math.min(0, startAt + Math.sign(moved))); });
    };
    addEventListener('touchend', (e) => letGo(e.changedTouches[0].clientX));
    addEventListener('mouseup', (e) => letGo(e.clientX));
    rail.addEventListener('click', (e) => { if (Math.abs(e.clientX - startX) > 6 && e.detail) e.preventDefault(); }, true);
    let frame = 0;
    const tick = () => { slider.update(); frame = requestAnimationFrame(tick); };
    new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      if (entry.isIntersecting) tick();
    }).observe(rail);
  });

  /* Ask to join, in place. Without script the form posts and the page reloads. */
  document.querySelectorAll('[data-ask]').forEach((trip) => {
    const open = trip.querySelector('[data-ask-open]');
    const form = trip.querySelector('form');
    const status = form.querySelector('.ask__status');
    const send = form.querySelector('[type="submit"]');
    form.hidden = true;
    open.hidden = false;
    open.addEventListener('click', () => {
      form.hidden = !form.hidden;
      open.setAttribute('aria-expanded', String(!form.hidden));
      open.textContent = form.hidden ? 'Ask to join' : 'Close';
      if (!form.hidden) form.querySelector('input[name="message"]').focus();
    });
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      status.textContent = '';
      send.setAttribute('aria-busy', 'true'); send.disabled = true;
      try {
        const res = await fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'X-Requested-With': 'XMLHttpRequest' } });
        const data = await res.json();
        if (data.status !== 'success') { status.textContent = data.message; return; }
        form.remove();
        const done = document.createElement('p');
        done.className = 'trip__state'; done.tabIndex = -1; done.textContent = 'Asked, waiting';
        open.replaceWith(done); done.focus();
      } catch {
        status.textContent = 'That did not send. Check your connection and try again.';
      } finally {
        send.removeAttribute('aria-busy'); send.disabled = false;
      }
    });
  });

  /* Seats: plus and minus, and the cab that redraws beside the form. */
  document.querySelectorAll('[data-stepper]').forEach((stepper) => {
    const input = stepper.querySelector('input');
    const cab = document.querySelector('[data-cab]');
    const draw = () => {
      if (!cab) return;
      const seats = Math.max(0, Math.floor(Number(input.value) || 0));
      cab.querySelectorAll('.seat--open').forEach((el) => el.remove());
      const columns = seats > 5 ? 1 : seats;
      for (let i = 0; i < columns; i++) {
        const li = document.createElement('li'); li.className = 'seat--open';
        const label = document.createElement('span'); label.textContent = seats > 5 ? `${seats} open seats` : 'Open';
        li.append(label); cab.append(li);
      }
    };
    stepper.addEventListener('click', (e) => {
      const by = Number(e.target.closest('[data-step]')?.dataset.step || 0);
      if (!by) return;
      input.value = Math.max(Number(input.min) || 1, (Number(input.value) || 0) + by);
      draw();
    });
    input.addEventListener('input', draw);
    draw();
  });

  /* Show the chosen photo before it is uploaded. */
  document.querySelectorAll('[data-photo]').forEach((photo) => {
    const input = photo.querySelector('input'), frame = photo.querySelector('.photo__frame');
    input.addEventListener('change', () => {
      const [file] = input.files;
      if (!file) return;
      const img = new Image(); img.alt = ''; img.src = URL.createObjectURL(file);
      img.onload = () => URL.revokeObjectURL(img.src);
      frame.replaceChildren(img);
    });
  });

  /* Password check on the sign-up form, beside the field. */
  document.querySelectorAll('[data-match]').forEach((second) => {
    const first = document.getElementById(second.dataset.match);
    const check = () => second.setCustomValidity(second.value && second.value !== first.value ? 'The two passwords do not match.' : '');
    first.addEventListener('input', check); second.addEventListener('input', check);
  });
})();
