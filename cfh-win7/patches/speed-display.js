function decodeSpeed(stats,t) {
    const estimate = stats.estimatedTokens || 0;
    const ms = stats.decodeMs + (stats.estimatedMs || 0);
    if (!(ms > 0)) return stats.steps ? "速度暂无数据" : null;
    const rate = 1000 * (stats.decodeTokens + estimate) / ms;
    const text = t("message.tokensPerSecond", {tps: rate > 0 && rate < 0.1 ? "<0.1" : formatTokensPerSecond(rate)});
    return estimate > 0 ? "约 " + text + "（估算）" : text;
}
