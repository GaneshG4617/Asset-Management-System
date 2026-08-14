import { Navigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import LoginForm from '../components/login/LoginForm';
import LoginLayout from '../components/login/LoginLayout';
import ProductHero from '../components/login/ProductHero';
import '../components/login/login.css';

export default function Login() {
  const { user, loading } = useAuth();

  if (!loading && user) return <Navigate to="/" replace />;

  return <LoginLayout hero={<ProductHero />} form={<LoginForm />} />;
}
