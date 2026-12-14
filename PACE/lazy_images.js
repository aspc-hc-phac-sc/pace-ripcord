// lazy_images.js

(() => {
  const isShown = (el) => el.checkVisibility({ visibilityProperty: true });
  const hasLazyMarker = (el) => /lazy/i.test(el.className) ||
    el.getAttributeNames().some((name) => /^data-.*(src|bg)/i.test(name));

  const reported = new WeakSet();
  window.IntersectionObserver = new Proxy(window.IntersectionObserver, {
    construct(target, [callback, options], newTarget) {
      if (typeof callback !== 'function') return Reflect.construct(target, [callback, options], newTarget);
      const keepOnScreen = (entries, obs) => {
        entries = entries.filter((e) => e.isIntersecting || !reported.has(e.target));
        if (entries.length) callback.call(obs, entries, obs);
      };
      const observer = Reflect.construct(target, [keepOnScreen, options], newTarget);
      const observe = observer.observe;
      observer.observe = function (el) {
        observe.call(this, el);
        setTimeout(() => {
          if (!(el.tagName === 'IMG' || hasLazyMarker(el)) || !isShown(el)) return;
          reported.add(el);
          const rect = el.getBoundingClientRect();
          callback.call(observer, [{ target: el, isIntersecting: true, intersectionRatio: 1, time: performance.now(),
                                     boundingClientRect: rect, intersectionRect: rect, rootBounds: null }], observer);
        }, 0);
      };
      return observer;
    },
  });

  const startImages = () => {
    let started = 0;
    for (const img of document.querySelectorAll('img[loading="lazy"]')) {
      if (isShown(img)) { img.loading = 'eager'; started++; }
    }
    const lazySizes = window.lazySizes;
    if (lazySizes?.loader) {
      for (const el of [...document.getElementsByClassName(lazySizes.cfg.lazyClass)]) {
        if (isShown(el)) { lazySizes.loader.unveil(el); started++; }
      }
    }
    return started;
  };
  document.addEventListener('DOMContentLoaded', startImages);
  addEventListener('load', startImages);

  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  const finished = (img) => new Promise((done) => {
    img.addEventListener('load', done, { once: true });
    img.addEventListener('error', done, { once: true });
  });
  const contentImages = () => [...document.images].filter((img) => {
    if (!isShown(img)) return false;
    const r = img.getBoundingClientRect();
    if (r.right < 0 || r.left >= innerWidth) return false;     // inactive carousel slide
    return (r.width >= 40 && r.height >= 40) || hasLazyMarker(img);
  });
  const isPlaceholder = (img) => img.complete &&
    (!img.currentSrc || img.currentSrc.startsWith('data:') || (img.naturalWidth > 0 && img.naturalWidth <= 2));

  window[Symbol.for('pace.loadImages')] = async (budgetMs) => {
    const deadline = Date.now() + budgetMs;
    if (startImages()) await sleep(100);   // loaders swap in the real image on the next frame

    let scrolled = 0;
    const tops = contentImages().filter(isPlaceholder).map((img) => img.getBoundingClientRect().top + scrollY);
    if (tops.length) {
      for (let y = Math.min(...tops) - innerHeight / 2;
           y <= Math.max(...tops) && Date.now() < deadline - 500; y += innerHeight * 0.9) {
        scrollTo({ top: y, behavior: 'instant' });
        scrolled++;
        await sleep(200);
      }
      scrollTo({ top: 0, behavior: 'instant' });
    }

    const downloading = contentImages().filter((img) => !img.complete);
    await Promise.race([Promise.all(downloading.map(finished)), sleep(deadline - Date.now())]);
    return {
      scrolled,
      downloading: downloading.filter((img) => !img.complete).length,
      placeholders: contentImages().filter(isPlaceholder).length,
    };
  };
})();
