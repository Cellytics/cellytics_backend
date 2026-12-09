import { Alert } from './Alert';

export function SuccessAlert(props: { message: string; onClose?: () => void }) {
  return <Alert tone="success" {...props} />;
}
