  function resize(v) {
    const t = type(), w = P.live(), J = JSON.stringify, a = +w.wing.span; if (a === v) return;        // P.live(): el diseño de verdad; lo que se cambia aquí entra en el mismo paso de deshacer que P.set()
    const old = t && P.gallery.model(t.id, a), now = t && P.gallery.model(t.id, v);
    if (old && now) {                                  // los largueros y el nombre no se recalculan solos: si siguen siendo los del tipo, se ponen los del tamaño nuevo
      for (const k of ['wing', 'wing2', 'wing3', 'htail', 'vtail']) if (w[k] && now[k] && old[k] && J(w[k].spars) === J(old[k].spars)) w[k].spars = now[k].spars;
      if (w.wing.joiner && old.wing.joiner && J(w.wing.joiner) === J(old.wing.joiner)) w.wing.joiner = now.wing.joiner;
      if (w.name === old.name) w.name = now.name;
    }
    if (!(w.assist && w.assist.auto && w.assist.auto.wing) && !w.wing.spanPolicy) w.wing.spanPolicy = 'ar';   // ala puesta a mano: sin esto las cuerdas se quedan fijas y un ala pequeña sale rechoncha
    P.set('wing.span', v);
  }
