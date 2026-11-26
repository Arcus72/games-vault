'use client';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import './Header.scss';
import DynamicSearchBar from '../DynamicSearchBar/DynamicSearchBar';
import { useAuth } from '@/context/AuthContext';
import { logoutUser } from '@/lib/api';
import { showMessage } from '../Message/Message';

const links = [
  { href: '/', label: 'Galeria', onlyIfUserLogged: false },
  { href: '/biblioteka', label: 'Moja biblioteka', onlyIfUserLogged: true },
  { href: '/chatbot', label: 'Chat bot', onlyIfUserLogged: true },
];

export default function Header() {
  const pathname = usePathname();
  const { isLogged, logout } = useAuth();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [menuOpen]);

  const logoutHandler = () => {
    logoutUser()
      .then((res) => {
        logout();
        setMenuOpen(false);
        showMessage(res.message, 'success');
        router.replace('/');
        router.refresh();
      })
      .catch((error) => {
        showMessage(error.message, 'error');
      });
  };

  return (
    <header className='Header'>
      <Link className='Header__brand' href='/' onClick={() => setMenuOpen(false)}>
        <img className='Header__chest' src='/assets/chest.svg' alt='' />
        <span className='Header__title'>
          Games <span className='Header__titleAccent'>Vault</span>
        </span>
      </Link>

      <button
        type='button'
        className={`Header__menuToggle${menuOpen ? ' Header__menuToggle--open' : ''}`}
        aria-label={menuOpen ? 'Zamknij menu' : 'Otwórz menu'}
        aria-expanded={menuOpen}
        aria-controls='header-menu'
        onClick={() => setMenuOpen((prev) => !prev)}
      >
        <span className='Header__menuBar' />
        <span className='Header__menuBar' />
        <span className='Header__menuBar' />
      </button>

      <div
        id='header-menu'
        className={`Header__menu${menuOpen ? ' Header__menu--open' : ''}`}
      >
        <nav className='Header__nav'>
          {links
            .filter((l) => !l.onlyIfUserLogged || isLogged())
            .map((l) => (
              <Link
                key={l.href}
                href={l.href}
                onClick={() => setMenuOpen(false)}
                className={`Header__link${pathname === l.href ? ' Header__link--active' : ''}`}
              >
                {l.label}
              </Link>
            ))}
        </nav>

        <div className='Header__search'>
          <DynamicSearchBar />
        </div>

        <div className='Header__actions'>
          {isLogged() ? (
            <>
              <Link
                className='Header__userButton'
                href='/ustawienia'
                onClick={() => setMenuOpen(false)}
              >
                Ustawienia
              </Link>
              <button
                type='button'
                className='Header__userButton Header__userButton--logout'
                onClick={logoutHandler}
              >
                logout
              </button>
            </>
          ) : (
            <>
              <Link
                className='Header__userButton'
                href='/rejestrowanie'
                onClick={() => setMenuOpen(false)}
              >
                Zarejestruj się
              </Link>
              <Link
                className='Header__userButton'
                href='/logowanie'
                onClick={() => setMenuOpen(false)}
              >
                Zaloguj
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
