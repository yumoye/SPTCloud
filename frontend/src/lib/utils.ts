import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

/** Joins class names. Of two that contradict each other, the later one wins. */
export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));
