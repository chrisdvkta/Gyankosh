"use client";
import { useRouter } from "next/navigation";
import { ProfilePicker } from "@/components/ProfilePicker";

export default function ProfilesPage() {
  const router = useRouter();
  return <ProfilePicker onPicked={() => router.push("/")} />;
}
