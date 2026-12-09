"use client";

import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

// Test page for the shared UI kit (task #7). Open http://localhost:3000/ui-test
export default function UiTestPage() {
  return (
    <main className="flex flex-1 items-center justify-center p-8">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>בדיקת רכיבים</CardTitle>
          <CardDescription>כפתור, שדה, תווית, כרטיס והודעה קופצת</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          <Label htmlFor="email">אימייל</Label>
          <Input id="email" type="email" placeholder="dana@bakery.co.il" />
          <Label htmlFor="password">סיסמא</Label>
          <Input id="password" type="password" />
        </CardContent>
        <CardFooter className="flex gap-2">
          <Button onClick={() => toast.success("הפרופיל נשמר בהצלחה")}>
            שמירה
          </Button>
          <Button variant="outline">ביטול</Button>
        </CardFooter>
      </Card>
    </main>
  );
}
