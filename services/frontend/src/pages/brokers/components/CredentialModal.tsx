import { useState } from "react";
import { Modal, Button, Input } from "@/components/ui";

export interface CredentialModalProps {
  open: boolean;
  onClose: () => void;
  brokerName: string;
  brokerDisplayName: string;
  onSave: (credentials: {
    apiKey: string;
    apiSecret: string;
    totpSecret?: string;
  }) => void | Promise<void>;
}

export default function CredentialModal({
  open,
  onClose,
  brokerName: _brokerName,
  brokerDisplayName,
  onSave,
}: CredentialModalProps) {
  const [apiKey, setApiKey] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [totpSecret, setTotpSecret] = useState("");

  const handleSave = async () => {
    await onSave({
      apiKey,
      apiSecret,
      totpSecret: totpSecret.trim() || undefined,
    });
    setApiKey("");
    setApiSecret("");
    setTotpSecret("");
    onClose();
  };

  const handleCancel = () => {
    setApiKey("");
    setApiSecret("");
    setTotpSecret("");
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={handleCancel}
      title={`Manage Credentials — ${brokerDisplayName}`}
      size="md"
      actions={
        <>
          <Button variant="secondary" onClick={handleCancel}>
            Cancel
          </Button>
          <Button variant="primary" onClick={handleSave}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Input
          label="API Key"
          value={apiKey}
          onChange={(e) => setApiKey(e.target.value)}
          placeholder="Enter API key"
        />
        <Input
          label="API Secret"
          type="password"
          value={apiSecret}
          onChange={(e) => setApiSecret(e.target.value)}
          placeholder="Enter API secret"
        />
        <Input
          label="TOTP Secret (optional)"
          type="password"
          value={totpSecret}
          onChange={(e) => setTotpSecret(e.target.value)}
          placeholder="Enter TOTP secret for 2FA"
        />
      </div>
    </Modal>
  );
}
