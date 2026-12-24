import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center whitespace-nowrap rounded-md text-sm font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "bg-[#C8FF32] text-[#080A0D] font-semibold shadow-[0_0_16px_rgba(200,255,50,0.22)] hover:bg-[#D5FF5C] hover:shadow-[0_0_22px_rgba(200,255,50,0.38)]",
        secondary:
          "border border-border bg-secondary text-secondary-foreground hover:border-cyan-400/45 hover:bg-secondary/80",
        outline:
          "border border-border bg-transparent text-foreground hover:border-[#C8FF32]/60 hover:bg-[#C8FF32]/10 hover:text-[#C8FF32]",
        ghost: "text-muted-foreground hover:bg-secondary/70 hover:text-foreground",
      },
      size: {
        default: "h-9 px-4 py-2",
        sm: "h-8 rounded-md px-3 text-xs",
        lg: "h-10 rounded-md px-5",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, ...props }, ref) => (
    <button
      ref={ref}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  ),
);
Button.displayName = "Button";
