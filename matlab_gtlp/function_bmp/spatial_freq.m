function freq = spatial_freq(pitch,N)
% 生成离散空间频率序列
if min(N)==1
    N = max(N);
end
freq = 1./N/pitch .* ind2ord(1:prod(N),N);

