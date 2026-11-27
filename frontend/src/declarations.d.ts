import type React from 'react';
// Tell TypeScript to allow importing .jsx modules
declare module "*.jsx" {
  const content: React.ComponentType;
  export default content;
}

// Allow importing images and other assets
declare module "*.svg" {
  const content: string;
  export default content;
}

declare module "*.png" {
  const content: string;
  export default content;
}

declare module "*.jpg" {
  const content: string;
  export default content;
}

declare module "*.jpeg" {
  const content: string;
  export default content;
}

declare module "*.gif" {
  const content: string;
  export default content;
}
