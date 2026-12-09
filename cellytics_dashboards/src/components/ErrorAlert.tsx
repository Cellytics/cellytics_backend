import { Alert } from './Alert';

export function ErrorAlert(props: { message: string; onClose?: () => void }) {
  return <Alert tone="error" {...props} />;
}
