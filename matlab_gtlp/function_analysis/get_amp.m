function [amp_raw,index]=get_amp(x,z,num_col,peak_prom)
if nargin<4
    peak_prom = linspace(max(z)/100,max(z)/5,num_col);
end
% z = interp1(x(~isnan(z)),z(~isnan(z)),x);
fig = figure;
plot(z)
title('Input column pos')
[x_put,~] = ginput(num_col);
x_put = round([x_put(:)',length(z)]);
close(fig)

amp_raw = zeros(1,num_col);
ind_max = zeros(1,num_col);
ind_min = zeros(1,num_col);
for jj=1:num_col
    z_tmp = z(x_put(jj):x_put(jj+1));
    [~,locs_max] = findpeaks(z_tmp,'MinPeakProminence',peak_prom(jj));
    [~,locs_min] = findpeaks(-z_tmp,'MinPeakProminence',peak_prom(jj));
    try
        ind_max(jj) = x_put(jj) + locs_max(1)-1;
        ind_min(jj) = x_put(jj) + locs_min(1)-1;
        amp_raw(jj) = z(ind_max(jj))-z(ind_min(jj));
    catch
        error(['Wrong amp after ind#' num2str(ind_max(jj-1))])
    end
end
index = [ind_min;ind_max];
% show all clips
figure
plot(x,z,'b'), hold on
plot(x(ind_max),z(ind_max),'*r')
plot(x(ind_min),z(ind_min),'*k')

x_mean = (x(ind_max)+x(ind_min))/2;
z_mean = (z(ind_max)+z(ind_min))/2;
plot(x_mean,z_mean,'-o')
plot(x_mean,amp_raw,'-o')
grid on,grid minor,axis tight
title('Amp. from Raw data 图上点击来关闭')
xlabel('x pos')
ylabel('Depth')
ginput(1)
close
end