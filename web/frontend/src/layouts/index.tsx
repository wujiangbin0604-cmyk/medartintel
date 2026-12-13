import React from 'react';
import { useLocation, useOutlet } from '@umijs/max';
import WelcomeOnboarding from '@/components/onboarding/WelcomeOnboarding';
import MedicalLayout from './MedicalLayout';

export default function Layout() {
  const { pathname } = useLocation();
  const outlet = useOutlet();
  const studio = ['/', '/analysis', '/replay'].includes(pathname);
  return (
    <>
      {studio ? outlet : <MedicalLayout />}
      {(pathname === '/' || pathname === '/dashboard') && <WelcomeOnboarding />}
    </>
  );
}
