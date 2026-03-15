/**
 * TextGenerateEffect — text appears word-by-word with a stagger animation.
 * Aceternity-inspired, uses motion/react for per-word opacity transitions.
 */
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";

interface TextGenerateEffectProps {
  words: string;
  className?: string;
  /** Delay between each word in ms (default 80) */
  delay?: number;
  /** Text tag to render (default "h1") */
  as?: "h1" | "h2" | "h3" | "p" | "span";
}

export function TextGenerateEffect({
  words,
  className,
  delay = 80,
  as: Tag = "h1",
}: TextGenerateEffectProps) {
  const wordArray = words.split(" ");
  const [started, setStarted] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setStarted(true), 100);
    return () => clearTimeout(t);
  }, []);

  return (
    <Tag className={cn("font-bold", className)}>
      {wordArray.map((word, i) => (
        <span key={`${word}-${i}`}>
          <motion.span
            className="inline-block"
            initial={{ opacity: 0, y: 4 }}
            animate={started ? { opacity: 1, y: 0 } : {}}
            transition={{
              duration: 0.3,
              delay: (i * delay) / 1000,
              ease: "easeOut",
            }}
          >
            {word}
          </motion.span>
          {i < wordArray.length - 1 && " "}
        </span>
      ))}
    </Tag>
  );
}
