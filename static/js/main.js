function initSelects(root) {
    // Select2 Initialisation
    if (typeof jQuery !== 'undefined' && typeof jQuery.fn.select2 !== 'undefined') {
        jQuery(root).find('.neu-select-multiple[data-tags="true"]').not('.select2-hidden-accessible').select2({width: '100%', tags: true});
        jQuery(root).find('.neu-select-multiple:not([data-tags="true"])').not('.select2-hidden-accessible').select2({
            placeholder: "Select options",
            allowClear: true,
            width: '100%',
            tags: false
        });
        jQuery(root).find('.country-select').not('.select2-hidden-accessible').select2({width: '100%', minimumResultsForSearch: 0});
        jQuery(root).find('.neu-select:not(.country-select)').not('.select2-hidden-accessible').select2({
            minimumResultsForSearch: Infinity,
            width: '100%'
        });
    }
}

document.addEventListener('DOMContentLoaded', () => {

    // Initialise Lucide Icons
    if (typeof lucide !== 'undefined') {
        lucide.createIcons();
    }

    initSelects(document);
    if (window.jQuery) {
        jQuery(document).on('select2:open select2:close', () => {
            queueMicrotask(() => document.documentElement.classList.toggle('dropdown-open', Boolean(document.querySelector('.select2-dropdown'))));
        });
    }
    document.addEventListener('wheel', event => {
        const menu = event.target.closest('.select2-dropdown');
        if (!menu) return;
        const list = menu.querySelector('.select2-results__options');
        if (!list) return;
        if (event.ctrlKey || !event.deltaY) return;
        event.preventDefault();
        event.stopPropagation();
        const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? list.clientHeight : 1;
        list.scrollTop += event.deltaY * unit;
    }, {passive:false, capture:true});
    // Nav Scroll Effect
    const navbar = document.getElementById('navbar');
    if (navbar) {
        let lastScroll = 0;
        window.addEventListener('scroll', () => {
            const currentScroll = window.pageYOffset;
            if (currentScroll > 50) {
                navbar.classList.add('scrolled');
            } else {
                navbar.classList.remove('scrolled');
            }
            lastScroll = currentScroll;
        });
    }

    // Mobile Nav Toggle
    const navToggle = document.getElementById('nav-toggle');
    const navLinks = document.getElementById('nav-links');
    if (navToggle && navLinks) {
        function setMenuOpen(open) {
            navLinks.classList.toggle('open', open);
            navToggle.classList.toggle('active', open);
            navToggle.setAttribute('aria-expanded', String(open));
        }
        navToggle.addEventListener('click', () => setMenuOpen(!navLinks.classList.contains('open')));
        document.addEventListener('click', event => {
            if (!navToggle.contains(event.target) && (!navLinks.contains(event.target) || event.target.closest('a'))) {
                setMenuOpen(false);
            }
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && navLinks.classList.contains('open')) {
                setMenuOpen(false);
                navToggle.focus();
            }
        });
        matchMedia('(max-width: 768px)').addEventListener('change', () => setMenuOpen(false));
    }

    // GSAP Scroll Reveal
    if (typeof gsap !== 'undefined' && typeof ScrollTrigger !== 'undefined' && matchMedia('(prefers-reduced-motion: no-preference)').matches) {

        // Fade up reveals
        gsap.utils.toArray('.reveal').forEach((el) => {
            gsap.to(el, {
                opacity: 1,
                y: 0,
                duration: 0.8,
                ease: 'power3.out',
                scrollTrigger: {
                    trigger: el,
                    start: 'top 85%',
                    toggleActions: 'play none none none',
                },
            });
        });

        // Slide from left
        gsap.utils.toArray('.reveal-left').forEach((el) => {
            gsap.to(el, {
                opacity: 1,
                x: 0,
                duration: 0.8,
                ease: 'power3.out',
                scrollTrigger: {
                    trigger: el,
                    start: 'top 85%',
                },
            });
        });

        // Slide from right
        gsap.utils.toArray('.reveal-right').forEach((el) => {
            gsap.to(el, {
                opacity: 1,
                x: 0,
                duration: 0.8,
                ease: 'power3.out',
                scrollTrigger: {
                    trigger: el,
                    start: 'top 85%',
                },
            });
        });

        // Scale reveals
        gsap.utils.toArray('.reveal-scale').forEach((el) => {
            gsap.to(el, {
                opacity: 1,
                scale: 1,
                duration: 0.6,
                ease: 'back.out(1.7)',
                scrollTrigger: {
                    trigger: el,
                    start: 'top 85%',
                },
            });
        });

        // Stagger children
        gsap.utils.toArray('.stagger-children').forEach((container) => {
            const children = container.children;
            gsap.from(children, {
                opacity: 0,
                y: 30,
                duration: 0.6,
                stagger: 0.1,
                ease: 'power3.out',
                scrollTrigger: {
                    trigger: container,
                    start: 'top 80%',
                },
            });
        });

        // Hero animations
        const heroTag = document.querySelector('.hero-tag');
        const heroTitle = document.querySelector('.hero h1');
        const heroSubtitle = document.querySelector('.hero-subtitle');
        const heroActions = document.querySelector('.hero-actions');
        const heroStats = document.querySelector('.hero-stats');
        const heroVisual = document.querySelector('.hero-visual');

        if (heroTag) {
            const heroTl = gsap.timeline({ delay: 0.3 });
            heroTl
                .from(heroTag, { opacity: 0, y: 20, duration: 0.6, ease: 'power3.out' })
                .from(heroTitle, { opacity: 0, y: 40, duration: 0.8, ease: 'power3.out' }, '-=0.3')
                .from(heroSubtitle, { opacity: 0, y: 30, duration: 0.6, ease: 'power3.out' }, '-=0.4')
                .from(heroActions, { opacity: 0, y: 20, duration: 0.6, ease: 'power3.out' }, '-=0.3')
                .from(heroStats, { opacity: 0, y: 20, duration: 0.6, ease: 'power3.out' }, '-=0.3');

            if (heroVisual) {
                heroTl.from(heroVisual, {
                    opacity: 0,
                    x: 60,
                    duration: 1,
                    ease: 'power3.out'
                }, '-=1.2');
            }
        }
    }

    // Auto-dismis Alert
    document.querySelectorAll('.alert').forEach((alert) => {
        setTimeout(() => {
            alert.style.transition = 'all 0.4s ease';
            alert.style.opacity = '0';
            alert.style.transform = 'translateY(-20px)';
            setTimeout(() => alert.remove(), 400);
        }, 5000);
    });

    // Counter Animation
    function animateCounter(el, target, duration = 2000) {
        let start = 0;
        const increment = target / (duration / 16);
        const isFloat = target % 1 !== 0;

        function step() {
            start += increment;
            if (start >= target) {
                el.textContent = isFloat ? target.toFixed(0) : target.toLocaleString();
                return;
            }
            el.textContent = isFloat ? Math.floor(start).toLocaleString() : Math.floor(start).toLocaleString();
            requestAnimationFrame(step);
        }
        step();
    }

    // Observe stat numbers
    const statNumbers = document.querySelectorAll('[data-count]');
    if (statNumbers.length > 0) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const target = parseInt(entry.target.dataset.count);
                    animateCounter(entry.target, target);
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.5 });

        statNumbers.forEach(el => observer.observe(el));
    }

    // WhatsApp-style Profile Photo Viewer (event-delegated for AJAX-updated cards)
    const photoModal = document.getElementById('global-photo-modal');
    if (photoModal) {
        const photoTitle = document.getElementById('photo-viewer-name');
        const photoImg = document.getElementById('photo-viewer-img');
        const photoFallback = document.getElementById('photo-viewer-fallback');
        const photoActions = document.getElementById('photo-viewer-actions');
        const photoClose = document.getElementById('photo-viewer-close');

        function closePhotoModal() {
            photoModal.close();
        }

        photoModal.addEventListener('close', () => {
            document.body.style.overflow = '';
            photoActions.replaceChildren();
            photoActions.hidden = true;
            triggerElement?.focus();
        });

        let triggerElement;
        function openPhotoModal(trigger) {
            const name = trigger.dataset.photoName || 'Profile Photo';
            const src = trigger.dataset.photoSrc || '';
            const initial = (trigger.dataset.photoInitial || name.charAt(0) || '?').toUpperCase();
            const uploadTarget = trigger.dataset.photoUploadTarget || '';
            const editUrl = trigger.dataset.photoEditUrl || '';

            photoTitle.textContent = name;
            photoFallback.textContent = initial;
            if (src) {
                photoImg.src = src;
                photoImg.alt = name;
                photoImg.hidden = false;
                photoFallback.hidden = true;
            } else {
                photoImg.removeAttribute('src');
                photoImg.hidden = true;
                photoFallback.hidden = false;
            }

            photoActions.replaceChildren();
            if (uploadTarget) {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'neu-btn neu-btn-primary';
                btn.textContent = src ? 'Change Photo' : 'Upload Photo';
                btn.addEventListener('click', () => {
                    closePhotoModal();
                    document.getElementById(uploadTarget)?.click();
                });
                photoActions.append(btn);
                photoActions.hidden = false;
            } else if (editUrl) {
                const link = document.createElement('a');
                link.href = editUrl;
                link.className = 'neu-btn neu-btn-primary';
                link.textContent = src ? 'Change Photo' : 'Upload Photo';
                photoActions.append(link);
                photoActions.hidden = false;
            } else {
                photoActions.hidden = true;
            }

            triggerElement = trigger;
            photoModal.showModal();
            document.body.style.overflow = 'hidden';
            photoClose.focus();
        }

        document.addEventListener('click', (e) => {
            const trigger = e.target.closest('[data-photo-viewer]');
            if (trigger) {
                e.preventDefault();
                e.stopPropagation();
                openPhotoModal(trigger);
            }
        });

        document.addEventListener('keydown', (e) => {
            if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-photo-viewer]')) {
                e.preventDefault();
                openPhotoModal(e.target);
            }
        });

        photoImg.addEventListener('error', () => {
            photoImg.hidden = true;
            photoFallback.hidden = false;
        });
        photoClose.addEventListener('click', closePhotoModal);
        photoModal.addEventListener('click', (e) => {
            if (e.target === photoModal || e.target.classList.contains('photo-viewer-body')) {
                closePhotoModal();
            }
        });
    }

    console.log('%c✨ Tuition Connect loaded', 'color: #6c5ce7; font-weight: bold; font-size: 14px;');
});
