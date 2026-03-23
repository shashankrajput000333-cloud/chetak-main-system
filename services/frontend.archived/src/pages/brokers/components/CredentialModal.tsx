import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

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
    <Dialog open={open} onOpenChange={(isOpen) => { if (!isOpen) handleCancel(); }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Manage Credentials</DialogTitle>
          <DialogDescription>
            Update API credentials for {brokerDisplayName}.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="cred-api-key">API Key</Label>
            <Input
              id="cred-api-key"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Enter API key"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cred-api-secret">API Secret</Label>
            <Input
              id="cred-api-secret"
              type="password"
              value={apiSecret}
              onChange={(e) => setApiSecret(e.target.value)}
              placeholder="Enter API secret"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cred-totp">TOTP Secret (optional)</Label>
            <Input
              id="cred-totp"
              type="password"
              value={totpSecret}
              onChange={(e) => setTotpSecret(e.target.value)}
              placeholder="Enter TOTP secret for 2FA"
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={handleCancel}>Cancel</Button>
          <Button onClick={handleSave}>Save</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
