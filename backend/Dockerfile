FROM node:20-alpine

WORKDIR /app
COPY package.json server.mjs worker.js ./

EXPOSE 8787
ENV PORT=8787
CMD ["node", "server.mjs"]
