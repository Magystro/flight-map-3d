/** @type {import('next').NextConfig} */
// STATIC_EXPORT=1 produce una cartella "out" di file statici (usata dalla versione lite).
const nextConfig = {
  reactStrictMode: true,
  ...(process.env.STATIC_EXPORT ? { output: "export", trailingSlash: false } : {}),
};
export default nextConfig;
